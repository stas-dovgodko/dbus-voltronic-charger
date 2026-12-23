"""Exercise Voltronic firmware recovery without accessing real serial devices."""

import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from voltronic_charger import serial_port as port


RULE = (
    'ACTION=="add", SUBSYSTEM=="tty", ENV{ID_BUS}=="usb", '
    'ENV{ID_VENDOR_ID}=="1a86", ENV{ID_MODEL_ID}=="7523", '
    'ENV{ID_PATH_TAG}=="platform-test_usb-1_2", ENV{VE_SERVICE}="ignore", '
    'SYMLINK+="voltronic-charger"\n'
)


@unittest.skipUnless(os.name == "posix", "Venus requires POSIX symlinks")
class DedicatedPortTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        paths = patch.multiple(
            port, DEV=root / "dev", SAVED=root / "data" / port.RULE_NAME,
            LOCAL=root / "etc" / port.RULE_NAME, RUNTIME=root / "run" / port.RULE_NAME,
        )
        paths.start()
        self.addCleanup(paths.stop)
        for directory in (port.DEV, port.SAVED.parent, port.LOCAL.parent):
            directory.mkdir()
        port.SAVED.write_text(RULE)
        self.alias = port.DEV / "voltronic-charger"
        self.tty = port.DEV / "ttyUSB7"
        self.other = port.DEV / "ttyUSB0"
        self.tty.touch()
        self.other.touch()
        properties = {
            "ID_VENDOR_ID": "1a86", "ID_MODEL_ID": "7523",
            "ID_PATH_TAG": "platform-test_usb-1_2", "VE_SERVICE": "cgwacs:default",
        }
        self.devices = {
            self.tty: properties,
            self.other: dict(properties, ID_PATH_TAG="platform-test_usb-1_3"),
        }
        self.events = []
        for mock in (
            patch.object(Path, "is_char_device", return_value=True),
            patch.object(port, "_udev", side_effect=self.udev),
        ):
            mock.start()
            self.addCleanup(mock.stop)
        fuser = patch.object(port.subprocess, "run", return_value=subprocess.CompletedProcess(
            ["fuser"], 1, b"", b""))
        self.fuser = fuser.start()
        self.addCleanup(fuser.stop)

    def udev(self, *args):
        if args[0] == "info":
            device = Path(args[2].split("=", 1)[1])
            return "".join("{}={}\n".format(k, v) for k, v in self.devices[device].items())
        self.events.append(args)
        if args[0] == "trigger":
            self.assertEqual(args, ("trigger", "--action=add", "--subsystem-match=tty",
                                    "--sysname-match=ttyUSB7"))
            self.devices[self.tty]["VE_SERVICE"] = "ignore"
            if not self.alias.is_symlink():
                self.alias.symlink_to(self.tty)
        return ""

    def acquire(self):
        return port.prepare_dedicated_port(str(self.alias), "acquire")

    def test_firmware_loss_and_renumbering_then_restart_without_replay(self):
        self.assertTrue(self.acquire())
        self.assertEqual(port.RUNTIME.resolve(), port.SAVED)
        self.assertFalse(port.LOCAL.exists())
        self.assertEqual(self.alias.resolve(), self.tty)
        self.assertEqual([e[0] for e in self.events], ["control", "trigger", "settle"])
        self.fuser.assert_called_once_with(["fuser", str(self.tty)], capture_output=True, timeout=5)
        self.events.clear()
        self.assertTrue(self.acquire())
        self.assertEqual(self.events, [])

    def test_existing_link_with_stale_classification_and_no_alias(self):
        port.LOCAL.symlink_to(port.SAVED)
        self.assertTrue(self.acquire())
        self.assertFalse(port.RUNTIME.exists())
        self.assertEqual(self.devices[self.tty]["VE_SERVICE"], "ignore")

    def test_exact_gx_rule_and_existing_idle_alias_do_not_replay_events(self):
        tag = "platform-1c1c000_usb-usb-0_1_2_1_0"
        port.SAVED.write_text(RULE.replace("platform-test_usb-1_2", tag))
        port.LOCAL.symlink_to(port.SAVED)
        self.devices[self.tty].update(ID_PATH_TAG=tag, VE_SERVICE="ignore")
        self.alias.symlink_to(self.tty)
        self.assertTrue(self.acquire())
        self.assertEqual(self.events, [])
        self.fuser.assert_called_once()

    def test_foreign_rule_symlink_is_never_followed_or_removed(self):
        port.LOCAL.symlink_to("missing")
        with self.assertRaisesRegex(SystemExit, "Foreign"):
            self.acquire()
        port.remove_owned_links()
        self.assertTrue(port.LOCAL.is_symlink())
        self.assertEqual(self.events, [])

    def test_busy_or_failed_fuser_check_fails_closed(self):
        for status, stdout, stderr in ((0, b"123", b""), (1, b"", b"error"), (2, b"", b"")):
            self.fuser.return_value = subprocess.CompletedProcess(["fuser"], status, stdout, stderr)
            with self.assertRaisesRegex(SystemExit, "busy"):
                self.acquire()

    def test_pending_serial_starter_link_blocks_access_even_when_dangling(self):
        link = port.DEV / "serial-starter" / self.tty.name
        link.parent.mkdir()
        link.symlink_to("missing")
        with self.assertRaisesRegex(SystemExit, "exclusively"):
            self.acquire()
        self.assertTrue(link.is_symlink())
        self.fuser.assert_not_called()

    def test_failed_reclassification_blocks_access(self):
        with patch.object(port, "_udev", side_effect=lambda *a: self.udev(*a) if a[0] == "info" else ""):
            with self.assertRaisesRegex(SystemExit, "exclusively"):
                self.acquire()
        self.fuser.assert_not_called()

    def test_mismatched_and_ambiguous_adapters_are_never_triggered(self):
        original = self.devices[self.tty]
        self.devices[self.tty] = dict(original, ID_MODEL_ID="2303")
        with self.assertRaisesRegex(SystemExit, "found 0"):
            self.acquire()
        self.devices[self.tty] = self.devices[self.other] = original
        with self.assertRaisesRegex(SystemExit, "found 2"):
            self.acquire()
        self.assertFalse(any(event[0] == "trigger" for event in self.events))

    def test_no_replacement_of_foreign_alias(self):
        self.alias.symlink_to(self.other)
        with self.assertRaisesRegex(SystemExit, "foreign alias"):
            self.acquire()
        self.assertEqual(self.alias.resolve(), self.other)
        self.assertFalse(any(event[0] == "trigger" for event in self.events))

    def test_missing_or_broad_rule_never_activates(self):
        port.SAVED.unlink()
        with self.assertRaisesRegex(SystemExit, "Missing"):
            self.acquire()
        port.SAVED.write_text(RULE.replace("platform-test_usb-1_2", "*"))
        with self.assertRaisesRegex(SystemExit, "VID/PID"):
            self.acquire()
        self.assertFalse(port.RUNTIME.is_symlink())
        self.assertEqual(self.events, [])

    def test_keep_foreign_rules_and_remove_only_owned_links(self):
        port.LOCAL.write_text("user-managed")
        with self.assertRaisesRegex(SystemExit, "Conflicting"):
            self.acquire()
        port.RUNTIME.parent.mkdir()
        port.RUNTIME.symlink_to(port.SAVED)
        port.remove_owned_links()
        self.assertFalse(port.RUNTIME.is_symlink())
        self.assertEqual(port.LOCAL.read_text(), "user-managed")
        self.assertTrue(port.SAVED.exists())

    def test_release_and_legacy_ports_do_not_apply_rules(self):
        self.assertTrue(port.prepare_dedicated_port(str(self.alias), "release"))
        for action in ("acquire", "release"):
            self.assertFalse(port.prepare_dedicated_port("/dev/ttyUSB7", action))
        self.assertEqual(self.events, [])
        self.fuser.assert_not_called()
