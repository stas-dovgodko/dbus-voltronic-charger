"""Strict parsers for explicitly selected candidate protocol profiles."""

from __future__ import annotations

import re
from typing import Tuple

from .models import ChargeCurrentCapabilities, Pi30Flags, Pi30Settings, Pi30Status
from .protocol import ProtocolError


_BINARY_RE = re.compile(r"^[01]+$")


def parse_protocol_id(payload: str) -> str:
    if not payload.startswith("(") or len(payload) < 2:
        raise ProtocolError("invalid protocol identity response")
    value = payload[1:].strip()
    if not value or not re.match(r"^[A-Za-z0-9._-]+$", value):
        raise ProtocolError("invalid protocol identity value")
    return value


def parse_text_response(payload: str) -> str:
    if not payload.startswith("("):
        raise ProtocolError("response payload does not start with '('")
    value = payload[1:].strip()
    if value == "NAK":
        raise ProtocolError("inverter rejected or does not support the inquiry")
    return value


def parse_charge_current_options(payload: str) -> Tuple[int, ...]:
    """Parse an inverter-provided selectable current list without assumptions."""

    value = parse_text_response(payload)
    fields = value.split()
    if not fields:
        raise ProtocolError("charge-current option list is empty")
    options = []
    for field in fields:
        if not field.isdigit():
            raise ProtocolError(
                "invalid charge-current option: {!r}".format(field)
            )
        current = int(field)
        if current not in options:
            options.append(current)
    return tuple(options)


_FLAG_FIELDS = (
    ("a", "buzzer_enabled"),
    ("b", "overload_bypass_enabled"),
    ("c", "wide_ac_input_enabled"),
    ("j", "power_saving_enabled"),
    ("k", "lcd_reset_enabled"),
    ("p", "standby_buzzer_enabled"),
    ("u", "overload_restart_enabled"),
    ("v", "over_temperature_restart_enabled"),
    ("x", "backlight_enabled"),
    ("y", "primary_source_interrupt_alarm_enabled"),
    ("z", "fault_code_record_enabled"),
)


def parse_qflag(payload: str) -> Pi30Flags:
    """Parse enabled and disabled PI30 user flags."""

    value = parse_text_response(payload)
    if not value.startswith("E") or value.count("D") != 1:
        raise ProtocolError("QFLAG must contain one enabled and one disabled section")
    enabled_text, disabled_text = value[1:].split("D", 1)
    combined = enabled_text + disabled_text
    if len(combined) != len(set(combined)):
        raise ProtocolError("QFLAG contains duplicate flag codes")
    enabled = set(enabled_text)
    disabled = set(disabled_text)
    return Pi30Flags(
        **{
            attribute: (
                True if code in enabled else False if code in disabled else None
            )
            for code, attribute in _FLAG_FIELDS
        }
    )


def _qpiri_fields(payload: str):
    if not payload.startswith("("):
        raise ProtocolError("QPIRI response does not start with '('")
    fields = payload[1:].split()
    if len(fields) < 25:
        raise ProtocolError(
            "PI30 QPIRI requires at least 25 fields; received {}".format(len(fields))
        )
    return fields


def parse_qpiri_settings(payload: str) -> Pi30Settings:
    """Parse all normal operating settings from a classic PI30 QPIRI reply."""

    fields = _qpiri_fields(payload)

    def number(index, conversion, name):
        try:
            return conversion(fields[index])
        except (ValueError, IndexError) as exc:
            raise ProtocolError(
                "invalid QPIRI {}: {!r}".format(
                    name, fields[index] if index < len(fields) else None
                )
            ) from exc

    def option(index, allowed, name):
        value = number(index, int, name)
        if value not in allowed:
            raise ProtocolError("unsupported QPIRI {}: {}".format(name, value))
        return value

    return Pi30Settings(
        grid_rating_voltage=number(0, float, "grid rating voltage"),
        grid_rating_current=number(1, float, "grid rating current"),
        output_rating_voltage=number(2, float, "output rating voltage"),
        output_rating_frequency=number(3, float, "output rating frequency"),
        output_rating_current=number(4, float, "output rating current"),
        output_apparent_power_rating=number(5, int, "apparent power rating"),
        output_active_power_rating=number(6, int, "active power rating"),
        battery_rating_voltage=number(7, float, "battery rating voltage"),
        battery_recharge_voltage=number(8, float, "battery recharge voltage"),
        battery_cutoff_voltage=number(9, float, "battery cutoff voltage"),
        battery_bulk_voltage=number(10, float, "battery bulk voltage"),
        battery_float_voltage=number(11, float, "battery float voltage"),
        battery_type=option(12, tuple(range(10)), "battery type"),
        utility_charge_current_limit=number(
            13, int, "utility charge-current limit"
        ),
        total_charge_current_limit=number(14, int, "total charge-current limit"),
        input_voltage_range=option(15, (0, 1), "input voltage range"),
        output_source_priority=option(16, (0, 1, 2), "output source priority"),
        charger_source_priority=option(
            17, (0, 1, 2, 3), "charger source priority"
        ),
        maximum_parallel_units=number(18, int, "maximum parallel units"),
        machine_type=fields[19],
        topology=option(20, (0, 1), "topology"),
        output_mode=option(21, tuple(range(8)), "output mode"),
        battery_redischarge_voltage=number(
            22, float, "battery redischarge voltage"
        ),
        pv_ok_condition=option(23, (0, 1), "PV OK condition"),
        pv_power_balance=option(24, (0, 1), "PV power balance"),
        maximum_cv_charge_time=(
            number(25, int, "maximum CV charge time") if len(fields) > 25 else None
        ),
        operation_logic=(
            option(26, (0, 1, 2), "operation logic") if len(fields) > 26 else None
        ),
    )



def parse_qpiri_charge_limits(payload: str) -> Tuple[int, int]:
    """Return current utility and total charge limits from PI30 QPIRI."""

    settings = parse_qpiri_settings(payload)
    return (
        settings.utility_charge_current_limit,
        settings.total_charge_current_limit,
    )


def parse_qpiri_charger_source_priority(payload: str) -> int:
    """Return the configured PI30 charger-source priority."""

    return parse_qpiri_settings(payload).charger_source_priority


def build_charge_current_capabilities(
    qpiri_payload: str,
    total_options_payload: str,
    utility_options_payload: str,
    qflag_payload: str = None,
) -> ChargeCurrentCapabilities:
    """Build capabilities exclusively from values returned by the inverter."""

    settings = parse_qpiri_settings(qpiri_payload)
    return ChargeCurrentCapabilities(
        utility_limit=settings.utility_charge_current_limit,
        total_limit=settings.total_charge_current_limit,
        selectable_utility_limits=parse_charge_current_options(
            utility_options_payload
        ),
        selectable_total_limits=parse_charge_current_options(total_options_payload),
        charger_source_priority=settings.charger_source_priority,
        settings=settings,
        flags=parse_qflag(qflag_payload) if qflag_payload is not None else None,
    )


def _number(value: str, conversion, name: str):
    try:
        return conversion(value)
    except ValueError as exc:
        raise ProtocolError("invalid {}: {!r}".format(name, value)) from exc


def _bits(value: str, width: int, name: str) -> str:
    if len(value) != width or _BINARY_RE.match(value) is None:
        raise ProtocolError("{} must be exactly {} binary digits".format(name, width))
    return value


def parse_qpigs_pi30(payload: str) -> Pi30Status:
    """Parse classic PI30 QPIGS with or without the King II extension.

    This parser must not be auto-selected merely from the inverter model name.
    The caller has to select the `pi30` profile after live identification.
    """

    if not payload.startswith("("):
        raise ProtocolError("QPIGS response does not start with '('")
    fields = payload[1:].split()
    if len(fields) not in (21, 24):
        raise ProtocolError(
            "PI30 QPIGS requires 21 or 24 fields; received {}".format(len(fields))
        )
    # KING-5000 VERFW:00050.05 appends three fields of unknown meaning.
    if len(fields) == 24 and not all(field.isdecimal() for field in fields[21:]):
        raise ProtocolError("PI30 QPIGS extension fields must contain only digits")

    return Pi30Status(
        grid_voltage=_number(fields[0], float, "grid voltage"),
        grid_frequency=_number(fields[1], float, "grid frequency"),
        output_voltage=_number(fields[2], float, "output voltage"),
        output_frequency=_number(fields[3], float, "output frequency"),
        output_apparent_power=_number(fields[4], int, "output apparent power"),
        output_active_power=_number(fields[5], int, "output active power"),
        output_load_percent=_number(fields[6], int, "output load percent"),
        bus_voltage=_number(fields[7], int, "bus voltage"),
        battery_voltage=_number(fields[8], float, "battery voltage"),
        reported_battery_charging_current=_number(
            fields[9], float, "reported battery charging current"
        ),
        battery_capacity_percent=_number(fields[10], int, "battery capacity"),
        heatsink_temperature=_number(fields[11], float, "heatsink temperature"),
        pv_input_current_for_battery=_number(
            fields[12], float, "PV input current for battery"
        ),
        pv_input_voltage=_number(fields[13], float, "PV input voltage"),
        scc_battery_voltage=_number(fields[14], float, "SCC battery voltage"),
        battery_discharge_current=_number(fields[15], float, "battery discharge current"),
        status_bits=_bits(fields[16], 8, "status bits"),
        battery_voltage_offset_10mv=_number(fields[17], int, "battery voltage offset"),
        eeprom_version=_number(fields[18], int, "EEPROM version"),
        pv_charging_power=_number(fields[19], int, "PV charging power"),
        extended_status_bits=_bits(fields[20], 3, "extended status bits"),
    )
