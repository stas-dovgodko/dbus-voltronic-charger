import unittest
from types import SimpleNamespace

from voltronic_charger.config import ControlConfig, PowerEstimationConfig
from voltronic_charger.main import (
    _RuntimeController,
    _identify,
    _read_available_charge_current_capabilities,
    _read_charge_current_capabilities,
    _set_charger_mode,
    _set_charge_current_limit,
    _set_operating_flag,
    _set_operating_setting,
    _utility_limit_for_ac_input_limit,
)
from voltronic_charger.models import ChargeCurrentCapabilities, Pi30Flags
from voltronic_charger.parser import parse_qpigs_pi30, parse_qpiri_settings
from voltronic_charger.protocol import ProtocolError, decode_response
from tests.test_parser import (
    DOCUMENTED_SHAPE,
    KING_II_24_FIELD_FRAME,
    KING_II_FIRST_CAPTURE,
    QPIRI_WITH_30A_UTILITY_AND_140A_TOTAL,
)


class FakeClient:
    def __init__(self, responses):
        self.responses = responses
        self.commands = []
        self.settings = []
        self.priorities = []
        self.operating_settings = []
        self.operating_flags = []
        self.close_count = 0

    def query(self, command):
        self.commands.append(command)
        response = self.responses[command]
        if isinstance(response, list):
            response = response.pop(0)
        if isinstance(response, Exception):
            raise response
        return response

    def set_charge_current_limit(
        self, scope, current, parallel_unit, utility_current_format
    ):
        self.settings.append(
            (scope, current, parallel_unit, utility_current_format)
        )

    def set_charger_source_priority(self, priority):
        self.priorities.append(priority)

    def set_operating_setting(self, name, value, parallel_unit):
        self.operating_settings.append((name, value, parallel_unit))

    def set_operating_flag(self, name, enabled):
        self.operating_flags.append((name, enabled))

    def close(self):
        self.close_count += 1


class FakeRuntimeService:
    def __init__(self):
        self.identities = []
        self.capabilities = []
        self.statuses = []
        self.disconnect_count = 0

    def set_identity(self, **identity):
        self.identities.append(identity)

    def set_capabilities(self, capabilities):
        self.capabilities.append(capabilities)

    def publish(self, status):
        self.statuses.append(status)

    def disconnect(self):
        self.disconnect_count += 1


def runtime_config(failure_threshold=2):
    return SimpleNamespace(
        control=SimpleNamespace(
            allow_current_limit_writes=False,
            allow_mode_writes=False,
            enabled_charger_source_priority=None,
            parallel_unit=0,
            utility_current_format="auto",
        ),
        power_estimation=PowerEstimationConfig(70.0, 95.0),
        failure_threshold=failure_threshold,
    )


class MainIdentificationTest(unittest.TestCase):
    def test_live_identity_and_qvfw2_fallback(self):
        client = FakeClient(
            {
                "QPI": "(PI30",
                "QMN": "(KING-5000",
                "QID": "(96332108100916",
                "QVFW": ProtocolError("NAK"),
                "QVFW2": "(VERFW2:00000.00",
            }
        )
        self.assertEqual(
            {
                "protocol_id": "PI30",
                "inverter_model": "KING-5000",
                "serial_number": "96332108100916",
                "firmware": "VERFW2:00000.00",
            },
            _identify(client),
        )
        self.assertEqual(["QPI", "QMN", "QID", "QVFW", "QVFW2"], client.commands)

    def test_wrong_protocol_is_rejected_before_publication(self):
        client = FakeClient({"QPI": "(PI18"})
        with self.assertRaises(ProtocolError):
            _identify(client)

    def test_other_pi30_model_is_accepted(self):
        client = FakeClient(
            {
                "QPI": "(PI30",
                "QMN": "(OTHER-PI30",
                "QID": ProtocolError("NAK"),
                "QVFW": ProtocolError("NAK"),
                "QVFW2": ProtocolError("NAK"),
            }
        )
        self.assertEqual("OTHER-PI30", _identify(client)["inverter_model"])

    def test_qmn_is_optional_for_compatible_pi30_device(self):
        client = FakeClient(
            {
                "QPI": "(PI30",
                "QMN": ProtocolError("NAK"),
                "QID": ProtocolError("NAK"),
                "QVFW": "(VERFW:00072.00",
            }
        )
        identity = _identify(client)
        self.assertEqual("PI30", identity["protocol_id"])
        self.assertNotIn("inverter_model", identity)

    def test_charge_current_capabilities_are_queried_from_inverter(self):
        client = FakeClient(
            {
                "QPIRI": (
                    "(230.0 21.7 230.0 50.0 21.7 5000 5000 48.0 46.0 "
                    "42.0 56.4 54.0 2 030 140 0 2 2 9 01 0 00 48.0 0 1 120"
                ),
                "QMCHGCR": "(010 020 060 080 100 120 140",
                "QMUCHGCR": "(002 010 020 030",
                "QFLAG": "(EakxyDbjuvz",
            }
        )
        capabilities = _read_charge_current_capabilities(client)
        self.assertEqual(30, capabilities.utility_limit)
        self.assertEqual(140, capabilities.total_limit)
        self.assertEqual(
            ["QPIRI", "QMCHGCR", "QMUCHGCR", "QFLAG"],
            client.commands,
        )

    def test_unavailable_capabilities_are_optional_for_telemetry(self):
        client = FakeClient({"QPIRI": ProtocolError("NAK")})
        self.assertIsNone(
            _read_available_charge_current_capabilities(client, required=False)
        )
        with self.assertRaises(ProtocolError):
            _read_available_charge_current_capabilities(client, required=True)

    def test_malformed_qflag_does_not_block_required_capabilities(self):
        client = FakeClient(
            {
                "QPIRI": QPIRI_WITH_30A_UTILITY_AND_140A_TOTAL,
                "QMCHGCR": "(010 020 060 080 100 120 140",
                "QMUCHGCR": "(002 010 020 030",
                "QFLAG": "(invalid",
            }
        )
        capabilities = _read_available_charge_current_capabilities(
            client, required=True
        )
        self.assertIsNone(capabilities.flags)
        self.assertEqual(140, capabilities.total_limit)

    def test_extended_qpigs_connects_despite_optional_identity_timeouts(self):
        client = FakeClient(
            {
                "QPI": "(PI30",
                "QMN": TimeoutError(),
                "QID": TimeoutError(),
                "QVFW": TimeoutError(),
                "QVFW2": TimeoutError(),
                "QPIGS": decode_response(KING_II_24_FIELD_FRAME),
                "QPIRI": QPIRI_WITH_30A_UTILITY_AND_140A_TOTAL,
                "QMCHGCR": "(010 020 140",
                "QMUCHGCR": "(002 010 030",
                "QFLAG": ProtocolError("NAK"),
            }
        )
        service = FakeRuntimeService()
        controller = _RuntimeController(client, runtime_config())
        controller.attach_service(service)
        controller.poll()
        self.assertTrue(controller.connected)
        self.assertEqual(53.2, service.statuses[-1].battery_voltage)
        self.assertEqual(30, service.capabilities[-1].utility_limit)

    def test_runtime_stays_alive_when_inverter_is_off_then_recovers(self):
        client = FakeClient(
            {
                "QPI": [ProtocolError("no response"), "(PI30"],
                "QMN": "(KING-5000",
                "QID": "(96332108100916",
                "QVFW": "(VERFW:00072.00",
                "QPIGS": DOCUMENTED_SHAPE,
                "QPIRI": ProtocolError("NAK"),
            }
        )
        service = FakeRuntimeService()
        controller = _RuntimeController(client, runtime_config())
        controller.attach_service(service)

        self.assertTrue(controller.poll())
        self.assertFalse(controller.connected)
        self.assertEqual(1, client.close_count)
        self.assertEqual([], service.statuses)

        self.assertTrue(controller.poll())
        self.assertTrue(controller.connected)
        self.assertEqual(1, len(service.statuses))
        self.assertEqual("PI30", service.identities[-1]["protocol_id"])

    def test_runtime_disconnects_without_exiting_and_reconnects(self):
        client = FakeClient(
            {
                "QPI": "(PI30",
                "QMN": "(KING-5000",
                "QID": "(96332108100916",
                "QVFW": "(VERFW:00072.00",
                "QPIGS": [
                    DOCUMENTED_SHAPE,
                    ProtocolError("timeout one"),
                    ProtocolError("timeout two"),
                    DOCUMENTED_SHAPE,
                ],
                "QPIRI": ProtocolError("NAK"),
            }
        )
        service = FakeRuntimeService()
        controller = _RuntimeController(client, runtime_config(failure_threshold=2))
        controller.attach_service(service)

        self.assertTrue(controller.poll())
        self.assertTrue(controller.poll())
        self.assertTrue(controller.connected)
        self.assertEqual(0, service.disconnect_count)

        self.assertTrue(controller.poll())
        self.assertFalse(controller.connected)
        self.assertEqual(1, service.disconnect_count)

        self.assertTrue(controller.poll())
        self.assertTrue(controller.connected)
        self.assertEqual(2, len(service.statuses))
        self.assertEqual(2, len(service.identities))

    def test_current_setting_is_allowlisted_and_verified_by_qpiri(self):
        client = FakeClient(
            {
                "QPIRI": (
                    "(230.0 21.7 230.0 50.0 21.7 5000 5000 48.0 46.0 "
                    "42.0 56.4 54.0 2 020 050 0 2 2 9 01 0 00 48.0 0 1 120"
                )
            }
        )
        capabilities = ChargeCurrentCapabilities(
            utility_limit=30,
            total_limit=60,
            selectable_utility_limits=(2, 10, 20, 30),
            selectable_total_limits=(10, 20, 30, 40, 50, 60),
        )
        _set_charge_current_limit(
            client,
            capabilities,
            ControlConfig(True, 0),
            "total",
            50,
        )
        self.assertEqual([("total", 50, 0, "auto")], client.settings)
        self.assertEqual(["QPIRI"], client.commands)

    def test_current_setting_accepts_integer_string_from_dbus_cli(self):
        client = FakeClient(
            {
                "QPIRI": (
                    "(230.0 21.7 230.0 50.0 21.7 5000 5000 48.0 46.0 "
                    "42.0 56.4 54.0 2 020 060 0 2 2 9 01 0 00 48.0 0 1 120"
                )
            }
        )
        capabilities = ChargeCurrentCapabilities(
            utility_limit=60,
            total_limit=60,
            selectable_utility_limits=(2, 10, 20, 30, 40, 50, 60),
            selectable_total_limits=(10, 20, 30, 40, 50, 60),
        )
        self.assertEqual(
            20,
            _set_charge_current_limit(
                client,
                capabilities,
                ControlConfig(True, 0),
                "utility",
                "20",
            ),
        )
        self.assertEqual([("utility", 20, 0, "auto")], client.settings)

    def test_current_setting_rejects_fractional_string(self):
        capabilities = ChargeCurrentCapabilities(
            utility_limit=60,
            total_limit=60,
            selectable_utility_limits=(2, 10, 20, 30, 40, 50, 60),
            selectable_total_limits=(10, 20, 30, 40, 50, 60),
        )
        with self.assertRaises(ProtocolError):
            _set_charge_current_limit(
                FakeClient({}),
                capabilities,
                ControlConfig(True, 0),
                "utility",
                "20.0",
            )

    def test_current_setting_rejects_value_outside_live_options_before_write(self):
        client = FakeClient({})
        capabilities = ChargeCurrentCapabilities(
            utility_limit=30,
            total_limit=60,
            selectable_utility_limits=(2, 10, 20, 30),
            selectable_total_limits=(10, 20, 30, 40, 50, 60),
        )
        with self.assertRaises(ProtocolError):
            _set_charge_current_limit(
                client,
                capabilities,
                ControlConfig(True, 0),
                "total",
                55,
            )
        self.assertEqual([], client.settings)

    def test_current_setting_fails_when_qpiri_does_not_confirm_it(self):
        client = FakeClient(
            {
                "QPIRI": (
                    "(230.0 21.7 230.0 50.0 21.7 5000 5000 48.0 46.0 "
                    "42.0 56.4 54.0 2 030 060 0 2 2 9 01 0 00 48.0 0 1 120"
                )
            }
        )
        capabilities = ChargeCurrentCapabilities(
            utility_limit=30,
            total_limit=60,
            selectable_utility_limits=(2, 10, 20, 30),
            selectable_total_limits=(10, 20, 30, 40, 50, 60),
        )
        with self.assertRaises(ProtocolError):
            _set_charge_current_limit(
                client,
                capabilities,
                ControlConfig(True, 0),
                "total",
                50,
            )

    def test_mode_off_uses_solar_only_and_verifies_qpiri(self):
        client = FakeClient(
            {
                "QPIRI": (
                    "(230.0 21.7 230.0 50.0 21.7 5000 5000 48.0 46.0 "
                    "42.0 56.4 54.0 2 030 060 0 2 3 9 01 0 00 48.0 0 1 120"
                )
            }
        )
        self.assertEqual(3, _set_charger_mode(client, 2, 2, 4))
        self.assertEqual([3], client.priorities)
        self.assertEqual(["QPIRI"], client.commands)

    def test_operating_flag_requires_matching_qflag_readback(self):
        flags = Pi30Flags(True, False, False, True, False, False, True, True, False)
        client = FakeClient({"QFLAG": "(EkxyDabjuvz"})
        verified = _set_operating_flag(
            client,
            flags,
            "buzzer_enabled",
            0,
        )
        self.assertFalse(verified.buzzer_enabled)
        self.assertEqual([("buzzer_enabled", False)], client.operating_flags)
        self.assertEqual(["QFLAG"], client.commands)

    def test_operating_setting_requires_ack_path_and_matching_qpiri_readback(self):
        response = QPIRI_WITH_30A_UTILITY_AND_140A_TOTAL.replace(
            "56.4 54.0", "55.2 54.0"
        )
        client = FakeClient({"QPIRI": response})
        settings = parse_qpiri_settings(
            QPIRI_WITH_30A_UTILITY_AND_140A_TOTAL
        )
        verified = _set_operating_setting(
            client,
            settings,
            ControlConfig(False, 0),
            "battery_bulk_voltage",
            "55.2",
        )
        self.assertEqual(55.2, verified.battery_bulk_voltage)
        self.assertEqual(
            [("battery_bulk_voltage", 55.2, 0)],
            client.operating_settings,
        )
        self.assertEqual(["QPIRI"], client.commands)

    def test_operating_setting_fails_on_qpiri_mismatch(self):
        client = FakeClient({"QPIRI": QPIRI_WITH_30A_UTILITY_AND_140A_TOTAL})
        settings = parse_qpiri_settings(
            QPIRI_WITH_30A_UTILITY_AND_140A_TOTAL
        )
        with self.assertRaises(ProtocolError):
            _set_operating_setting(
                client,
                settings,
                ControlConfig(False, 0),
                "battery_bulk_voltage",
                55.2,
            )

    def test_mode_on_requires_known_enabled_priority(self):
        client = FakeClient({})
        with self.assertRaises(ProtocolError):
            _set_charger_mode(client, 3, None, 1)
        self.assertEqual([], client.priorities)

    def test_ac_input_limit_maps_to_highest_safe_live_utility_option(self):
        status = parse_qpigs_pi30(DOCUMENTED_SHAPE)
        estimation = PowerEstimationConfig(70.0, 95.0)
        self.assertEqual(
            40,
            _utility_limit_for_ac_input_limit(
                estimation,
                status,
                (2, 10, 20, 30, 40, 50, 60),
                10.0,
            ),
        )
        self.assertEqual(
            60,
            _utility_limit_for_ac_input_limit(
                estimation,
                status,
                (2, 10, 20, 30, 40, 50, 60),
                15.0,
            ),
        )

    def test_ac_input_limit_requires_live_voltage_and_supported_floor(self):
        estimation = PowerEstimationConfig(70.0, 95.0)
        with self.assertRaises(ProtocolError):
            _utility_limit_for_ac_input_limit(
                estimation,
                parse_qpigs_pi30(KING_II_FIRST_CAPTURE),
                (2, 10, 20),
                10.0,
            )
        with self.assertRaises(ProtocolError):
            _utility_limit_for_ac_input_limit(
                estimation,
                parse_qpigs_pi30(DOCUMENTED_SHAPE),
                (10, 20),
                0.1,
            )


if __name__ == "__main__":
    unittest.main()
