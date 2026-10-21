"""Wire framing for Voltronic inquiries and guarded charger settings."""

from __future__ import annotations

import math
from typing import FrozenSet


class ProtocolError(ValueError):
    """A command or response violates the supported wire protocol."""


# The general command entry point remains inquiry-only. Current-limit setting
# frames can only be constructed through encode_charge_current_setting().
READ_ONLY_COMMANDS: FrozenSet[str] = frozenset(
    {
        "QPI",
        "QID",
        "QSID",
        "QVFW",
        "QVFW2",
        "QPIRI",
        "QFLAG",
        "QPIGS",
        "QMOD",
        "QPIWS",
        "QDI",
        "QMCHGCR",
        "QMUCHGCR",
        "QOPM",
        "QMN",
        "QGMN",
        "QBEQI",
    }
)

_RESERVED_CRC_BYTES = frozenset((0x0A, 0x0D, 0x28))


def crc16_xmodem(data: bytes) -> int:
    """Return CRC-16/XMODEM (polynomial 0x1021, initial value 0)."""

    crc = 0
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            if crc & 0x8000:
                crc = ((crc << 1) ^ 0x1021) & 0xFFFF
            else:
                crc = (crc << 1) & 0xFFFF
    return crc


def crc_bytes(data: bytes) -> bytes:
    """Return Voltronic's two wire CRC bytes.

    Q-command implementations escape a CRC byte that would collide with LF,
    CR, or the response start marker by incrementing it. Known command vectors
    are covered by tests so framing changes fail closed.
    """

    value = crc16_xmodem(data)
    high, low = value >> 8, value & 0xFF
    if high in _RESERVED_CRC_BYTES:
        high = (high + 1) & 0xFF
    if low in _RESERVED_CRC_BYTES:
        low = (low + 1) & 0xFF
    return bytes((high, low))


def encode_query(command: str) -> bytes:
    """Encode one explicitly allowlisted read-only inquiry."""

    if command not in READ_ONLY_COMMANDS:
        raise ProtocolError("command is not an allowlisted inquiry: {!r}".format(command))
    try:
        payload = command.encode("ascii")
    except UnicodeEncodeError as exc:
        raise ProtocolError("command must be ASCII") from exc
    return payload + crc_bytes(payload) + b"\r"


def encode_charge_current_setting(
    scope: str,
    current: int,
    parallel_unit: int = 0,
    utility_current_format: str = "standard",
) -> bytes:
    """Encode one narrowly scoped current-limit command.

    The caller must still validate ``current`` against the live selectable
    values reported by the inverter.
    """

    if isinstance(current, bool) or not isinstance(current, int):
        raise ProtocolError("charge-current setting must be an integer")
    if current < 0 or current > 999:
        raise ProtocolError("charge-current setting must be between 0 and 999 A")
    if isinstance(parallel_unit, bool) or not isinstance(parallel_unit, int):
        raise ProtocolError("parallel unit must be an integer")
    if parallel_unit < 0 or parallel_unit > 9:
        raise ProtocolError("parallel unit must be between 0 and 9")
    if utility_current_format not in {"standard", "parallel"}:
        raise ProtocolError(
            "utility current format must be standard or parallel"
        )

    if scope == "total":
        if current > 100:
            command = "MNCHGC{}{:03d}".format(parallel_unit, current)
        else:
            command = "MCHGC{:03d}".format(current)
    elif scope == "utility":
        if utility_current_format == "parallel":
            command = "MUCHGC{}{:03d}".format(parallel_unit, current)
        else:
            command = "MUCHGC{:03d}".format(current)
    else:
        raise ProtocolError("unknown charge-current setting scope: {!r}".format(scope))

    payload = command.encode("ascii")
    return payload + crc_bytes(payload) + b"\r"

def encode_operating_setting(name: str, value, parallel_unit: int = 0) -> bytes:
    """Encode one allowlisted normal PI30 operating setting."""

    enum_settings = {
        "battery_type": ("PBT{:02d}", tuple(range(10))),
        "input_voltage_range": ("PGR{:02d}", (0, 1)),
        "output_source_priority": ("POP{:02d}", (0, 1, 2)),
        "charger_source_priority": ("PCP{:02d}", (0, 1, 2, 3)),
        "pv_ok_condition": ("PPVOKC{}", (0, 1)),
        "pv_power_balance": ("PSPB{}", (0, 1)),
        "operation_logic": ("POPLG{:02d}", (0, 1, 2)),
    }
    voltage_settings = {
        "battery_recharge_voltage": "PBCV{:04.1f}",
        "battery_cutoff_voltage": "PSDV{:04.1f}",
        "battery_bulk_voltage": "PCVV{:04.1f}",
        "battery_float_voltage": "PBFT{:04.1f}",
        "battery_redischarge_voltage": "PBDV{:04.1f}",
    }

    if isinstance(parallel_unit, bool) or not isinstance(parallel_unit, int):
        raise ProtocolError("parallel unit must be an integer")
    if parallel_unit < 0 or parallel_unit > 9:
        raise ProtocolError("parallel unit must be between 0 and 9")

    if name in enum_settings:
        template, allowed = enum_settings[name]
        if isinstance(value, bool) or not isinstance(value, int):
            raise ProtocolError("{} must be an integer".format(name))
        if value not in allowed:
            raise ProtocolError("{} is not a supported {} value".format(value, name))
        command = template.format(value)
    elif name == "output_frequency":
        if isinstance(value, bool) or value not in (50, 60):
            raise ProtocolError("output frequency must be 50 or 60 Hz")
        command = "F{:02d}".format(int(value))
    elif name == "output_mode":
        if isinstance(value, bool) or not isinstance(value, int):
            raise ProtocolError("output mode must be an integer")
        if value not in tuple(range(5)):
            raise ProtocolError("output mode must be between 0 and 4")
        command = "POPM{}{}".format(parallel_unit, value)
    elif name in voltage_settings:
        if isinstance(value, bool):
            raise ProtocolError("{} must be numeric".format(name))
        try:
            numeric = float(value)
        except (TypeError, ValueError) as exc:
            raise ProtocolError("{} must be numeric".format(name)) from exc
        if not math.isfinite(numeric) or numeric < 0 or numeric > 99.9:
            raise ProtocolError("{} must be between 0.0 and 99.9 V".format(name))
        if abs(numeric * 10 - round(numeric * 10)) > 1e-9:
            raise ProtocolError("{} must use 0.1 V increments".format(name))
        command = voltage_settings[name].format(numeric)
    else:
        raise ProtocolError("unknown operating setting: {!r}".format(name))

    payload = command.encode("ascii")
    return payload + crc_bytes(payload) + b"\r"


_FLAG_CODES = {
    "buzzer_enabled": "a",
    "overload_bypass_enabled": "b",
    "wide_ac_input_enabled": "c",
    "power_saving_enabled": "j",
    "lcd_reset_enabled": "k",
    "standby_buzzer_enabled": "p",
    "overload_restart_enabled": "u",
    "over_temperature_restart_enabled": "v",
    "backlight_enabled": "x",
    "primary_source_interrupt_alarm_enabled": "y",
    "fault_code_record_enabled": "z",
}


def encode_operating_flag(name: str, enabled: bool) -> bytes:
    """Encode one allowlisted PI30 user-facing flag change."""

    if name not in _FLAG_CODES:
        raise ProtocolError("unknown operating flag: {!r}".format(name))
    if not isinstance(enabled, bool):
        raise ProtocolError("{} must be boolean".format(name))
    command = ("PE" if enabled else "PD") + _FLAG_CODES[name]
    payload = command.encode("ascii")
    return payload + crc_bytes(payload) + b"\r"


def encode_charger_source_priority(priority: int) -> bytes:
    """Encode one PI30 charger-source priority setting."""

    if isinstance(priority, bool) or not isinstance(priority, int):
        raise ProtocolError("charger-source priority must be an integer")
    if priority not in (0, 1, 2, 3):
        raise ProtocolError("charger-source priority must be between 0 and 3")
    payload = "PCP{:02d}".format(priority).encode("ascii")
    return payload + crc_bytes(payload) + b"\r"


def decode_response(frame: bytes) -> str:
    """Validate and decode one complete response frame, returning its payload."""

    if not isinstance(frame, bytes):
        raise ProtocolError("response frame must be bytes")
    if len(frame) < 4 or not frame.endswith(b"\r"):
        raise ProtocolError("response is incomplete or missing carriage return")
    payload, received_crc = frame[:-3], frame[-3:-1]
    if not payload.startswith(b"("):
        raise ProtocolError("response payload does not start with '('")
    expected_crc = crc_bytes(payload)
    if received_crc != expected_crc:
        raise ProtocolError(
            "response CRC mismatch: received {}, expected {}".format(
                received_crc.hex(), expected_crc.hex()
            )
        )
    try:
        return payload.decode("ascii")
    except UnicodeDecodeError as exc:
        raise ProtocolError("response payload is not ASCII") from exc
