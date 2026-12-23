"""Acquire the explicitly configured Voltronic udev alias on Venus OS."""

import os
from pathlib import Path
import re
import subprocess
import sys

DEV = Path("/dev")
RULE_NAME = "zz-voltronic-charger.rules"
SAVED = Path("/data/apps/dbus-voltronic-charger/udev") / RULE_NAME
LOCAL = Path("/etc/udev/rules.d") / RULE_NAME
RUNTIME = Path("/run/udev/rules.d") / RULE_NAME

# Accept only the documented single-adapter rule. Never replay a broad USB match.
RULE = re.compile(
    r'ACTION=="add",\s*SUBSYSTEM=="tty",\s*ENV\{ID_BUS\}=="usb",\s*'
    r'ENV\{ID_VENDOR_ID\}=="([0-9a-f]{4})",\s*'
    r'ENV\{ID_MODEL_ID\}=="([0-9a-f]{4})",\s*'
    r'ENV\{ID_PATH_TAG\}=="([A-Za-z0-9_.:+-]+)",\s*'
    r'ENV\{VE_SERVICE\}="ignore",\s*SYMLINK\+="voltronic-charger"'
)


def _udev(*args):
    return subprocess.check_output(["udevadm", *args], text=True, timeout=10)


def _properties(device):
    output = _udev("info", "--query=property", "--name=" + str(device))
    return dict(line.split("=", 1) for line in output.splitlines() if "=" in line)


def _identity(properties):
    return tuple(properties.get(key) for key in ("ID_VENDOR_ID", "ID_MODEL_ID", "ID_PATH_TAG"))


def _ensure_rule():
    if SAVED.is_symlink() or not SAVED.is_file():
        raise RuntimeError("Missing dedicated Voltronic rule: {}".format(SAVED))
    contents = SAVED.read_bytes()
    match = RULE.fullmatch(contents.decode().strip())
    if not match:
        raise RuntimeError("Expected one VID/PID/path-specific alias rule in {}".format(SAVED))
    for path in (LOCAL, RUNTIME):
        if os.path.lexists(path):
            if path.is_symlink():
                if path.resolve() != SAVED:
                    raise RuntimeError("Foreign Voltronic rule link: {}".format(path))
            elif not path.is_file() or path.read_bytes() != contents:
                raise RuntimeError("Conflicting Voltronic rule: {}".format(path))
            return match.groups(), False
    # Firmware replaces /etc. Use udev's volatile rules directory on read-only images.
    RUNTIME.parent.mkdir(parents=True, exist_ok=True)
    RUNTIME.symlink_to(SAVED)
    _udev("control", "--reload-rules")
    return match.groups(), True


def remove_owned_links():
    """Leave independent copies and foreign symlinks in place on uninstall."""
    changed = False
    for path in (LOCAL, RUNTIME):
        if path.is_symlink() and os.readlink(path) == str(SAVED):
            path.unlink()
            changed = True
    if changed:
        _udev("control", "--reload-rules")


def _acquire(alias):
    identity, reloaded = _ensure_rule()
    candidates = []
    for device in DEV.glob("tty*"):
        if not re.fullmatch(r"tty(?:USB|ACM)[0-9]+", device.name) or not device.is_char_device():
            continue
        properties = _properties(device)
        if _identity(properties) == identity:
            candidates.append((device, properties))
    if len(candidates) != 1:
        raise RuntimeError(
            "Expected exactly one matching Voltronic adapter, found {}".format(len(candidates))
        )
    device, props = candidates[0]
    if os.path.lexists(alias) and (not alias.is_symlink() or alias.resolve() != device):
        raise RuntimeError("Refusing to replace foreign alias {}".format(alias))

    if not alias.exists() or props.get("VE_SERVICE") != "ignore":
        # A rule reload alone does not reclassify an already attached adapter.
        if not reloaded:
            _udev("control", "--reload-rules")
        _udev("trigger", "--action=add", "--subsystem-match=tty", "--sysname-match=" + device.name)
        _udev("settle", "--timeout=5")
        props = _properties(device)

    if (
        not alias.is_symlink()
        or alias.resolve() != device
        or _identity(props) != identity
        or props.get("VE_SERVICE") != "ignore"
        or os.path.lexists(DEV / "serial-starter" / device.name)
    ):
        raise RuntimeError("Voltronic adapter is not exclusively assigned: {}".format(device))

    # On v3.87 the serial-starter PID may still own a logical lock on an idle
    # excluded tty. Never unlink that lock or run stop-tty against this port.
    users = subprocess.run(["fuser", str(device)], capture_output=True, timeout=5)
    if users.returncode != 1 or users.stdout.strip() or users.stderr.strip():
        raise RuntimeError("Voltronic port busy or ownership check failed: {}".format(device))
    print("Dedicated Voltronic adapter ready: {}".format(device), file=sys.stderr)


def prepare_dedicated_port(port, action):
    """Return False for ordinary ports that still require the Venus helpers."""
    alias = DEV / "voltronic-charger"
    if port != str(alias):
        return False
    if action == "acquire":
        try:
            _acquire(alias)
        except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
            raise SystemExit("Voltronic serial setup failed: {}".format(exc)) from exc
    # The dedicated adapter must stay excluded while the service is down.
    return True
