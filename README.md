# dbus-voltronic-charger

Venus OS driver for exposing a compatible Voltronic PI30 inverter/charger as
an additional `com.victronenergy.charger` service on a Cerbo GX.

The driver publishes battery-side charger telemetry, AC input/output data,
charger state, errors and guarded controls. It also installs a GUI v2 Device
List plugin for viewing the complete PI30 status, ratings, reported settings
and supported user-facing controls. Setting commands are disabled by default
and must be explicitly enabled in `config.ini`.

## Venus OS integration

The Voltronic charger appears alongside the native Victron inverter/chargers.
These screenshots show the tested King II 5000 installation:

![Voltronic King II in the Venus OS device list](docs/images/venus-device-list.png)

The standard device page exposes the charger switch and AC input-current
limit. Version 0.8.2 additionally installs a dedicated `Voltronic inverter`
Device List page with Live data, Charging settings, Inverter settings,
Behavior and alarms, and Ratings and diagnostics sections.

This live capture of the earlier standard page shows `49.60 V`, `20.0 A` DC
charging, an estimated `4.9 A` AC input current and no active error:

![Voltronic King II charger details in Venus OS](docs/images/venus-voltronic-charger.png)

## Compatibility

Runtime compatibility is based on protocol responses, not a hard-coded model
name. The driver requires:

- `QPI=PI30`;
- a CRC-valid `QPIGS` response with 21 or 24 fields;
- 2400 baud, 8N1 serial communication.

Version 0.8.4 supports the 24-field response captured on an Axpert King II
5k (`KING-5000`, `VERFW:00050.05`) in [issue #1](https://github.com/stas-dovgodko/dbus-voltronic-charger/issues/1).
Both layouts use the same first 21 fields. The driver checks that the three
extra fields contain only digits and ignores their values because their
meaning is unknown. Both layouts use the existing `pi30` profile.

`QMN`, `QID` and firmware inquiries are optional identity metadata. A missing
or different `QMN` value does not block telemetry. Current and Mode controls
additionally require valid `QPIRI`, `QMCHGCR` and `QMUCHGCR` responses; when
those are unavailable and controls are disabled, telemetry can still run.

## Tested hardware

- Inverter: Voltronic King II 5000.
- Protocol identity: `PI30`.
- Model response: `KING-5000`.
- Serial speed: 2400 baud, 8N1.
- Venus OS: v3.80 on Cerbo GX.
- Application directory: `/data/apps/dbus-voltronic-charger`.
- Dedicated inverter alias: `/dev/voltronic-charger`.
- Tested adapter: CH340/CH341, VID:PID `1a86:7523`.

The serial port is mandatory. TTY numbers in the examples can change on boot.
Verify the physical adapter before using a numbered port. See
[dedicated USB setup](#persistent-serial-starter-exclusion) for firmware recovery.

## Required RS-232 connection

This driver requires a direct PI30 serial connection to the inverter port
labelled **RS-232** or **RS-232 communication to PC**. The current driver does
not communicate through the inverter USB port, Wi-Fi, Ethernet, VE.Direct,
CAN/RS485 BMS port, remote-LCD port, parallel port or current-sharing port.
The [official Axpert King II manual](https://voltronicpower.com/content/download/Manual/Axpert-KING%20II-Wifi-manual-20210621.pdf)
shows RS-232, USB-to-PC, remote-panel and BMS connections as separate ports.

The normal hardware path is:

```text
Cerbo GX USB-A
    -> USB-to-RS232 adapter or model-specific USB/RS232 communication cable
    -> inverter RS-232 communication port
```

Connection requirements:

- use a real RS-232 interface with RS-232 electrical level conversion;
- do not connect a bare 3.3 V or 5 V TTL UART adapter directly to the inverter;
- the serial link needs TX, RX and signal ground, with TX and RX connected to
  the corresponding opposite signals at the other end;
- use the communication cable supplied with the inverter whenever possible;
- serial settings are `2400 baud`, `8 data bits`, `no parity`, `1 stop bit`
  (`8N1`), with no hardware or software flow control;
- connect only one software process to the tty at a time.

An RJ45-shaped socket is not automatically Ethernet or RS485. PI30-compatible
models and clones may use DB9, RJ45 or proprietary cable ends, and their pin
assignments are not guaranteed to match. There is deliberately no universal
RJ45 pinout in this project: use the cable and pin assignment from the manual
for the exact inverter model. Never connect an inverter communication socket
to the Cerbo Ethernet port merely because both use an RJ45 connector.

The confirmed King II installation uses a CH340/CH341-based USB serial cable
that reports `1a86:7523`. The USB chipset identifier alone
does not prove that an adapter provides RS-232 voltage levels; a bare CH340 TTL
module and a finished USB-to-RS232 cable can report the same chipset.

Configure the complete Linux device path:

```ini
[serial]
port = /dev/ttyUSB1
baudrate = 2400
```

Before activation, identify the adapter and confirm that no other service owns
that exact port:

```sh
udevadm info --query=property --name=/dev/ttyUSB1
ls -l /dev/serial/by-id/ /dev/serial/by-path/ 2>/dev/null
fuser /dev/ttyUSB1 2>/dev/null || true
```

A stable `/dev/serial/by-id/...` or `/dev/serial/by-path/...` link may be used
as `serial.port`; the driver resolves it only to acquire the corresponding tty
from Venus `serial-starter`. Do not run the probe and the D-Bus driver against
the same port simultaneously.

## D-Bus data model

The default service name is
`com.victronenergy.charger.voltronic_pi30`.

Standard charger paths include:

- `/Connected`, `/DeviceInstance`, `/ProductName`, `/CustomName`;
- `/Dc/0/Voltage`, `/Dc/0/Current`, `/Dc/0/Power`;
- `/State`, `/Mode`, `/ErrorCode`, `/NrOfOutputs`;
- `/Ac/In/L1/V`, `/Ac/In/L1/F`, `/Ac/In/L1/I`, `/Ac/In/L1/P`;
- `/Ac/In/CurrentLimit`;
- `/Ac/Out/L1/V`, `/Ac/Out/L1/F`, `/Ac/Out/L1/P`, `/Ac/Out/L1/S`;
- `/Ac/Out/L1/LoadPercentage`.

Driver-specific paths include:

- `/Settings/ChargeCurrentLimit`: total DC charging-current limit;
- `/Settings/UtilityChargeCurrentLimit`: utility charger DC-current limit;
- `/Settings/*`: QPIRI operating settings and QFLAG behavior/alarm flags;
- `/Ratings/*`: read-only nominal values and optional reported fields;
- `/Capabilities/ChargeCurrentLimits`: live `QMCHGCR` choices;
- `/Capabilities/UtilityChargeCurrentLimits`: live `QMUCHGCR` choices;
- `/Protocol/*`: identity, source flags, raw charging values and diagnostics.

The D-Bus service remains registered when the inverter is switched off. After
the configured number of consecutive read failures it publishes
`/Connected=0`, invalidates live measurements and continues reconnect attempts
at `poll_interval`. When the inverter returns, the same process revalidates
`QPI`, `QPIGS` and the available control capabilities before publishing live
values again. Control writes are refused while disconnected.

`/State` is `3` while AC charging is active and `0` otherwise. PI30 does not
provide enough information to claim specific Absorption or Float states.

### Current and power attribution

QPIGS reports one battery charging-current value. The driver publishes it as
the AC charger's `/Dc/0/Current` only during AC-only charging and calculates
`/Dc/0/Power` once as battery voltage multiplied by current.

PV charging power remains under `/Protocol/PvChargingPower`; it is not added to
the standard charger power. During simultaneous AC and SCC charging, standard
DC current and power are invalidated because PI30 cannot split the two sources
reliably. This avoids fabricated values and double counting.

### Estimated AC input

The shared PI30 QPIGS fields do not report measured AC input current or power.
For AC-only charging the driver estimates them as:

```text
AC input power = battery voltage * DC charge current / efficiency + self consumption
AC input current = AC input power / AC input voltage
```

The defaults are 70 W self-consumption and 95% efficiency. Both are
configurable. `/Protocol/AcInputPowerEstimated=1` marks these values as
estimated. AC output load is deliberately not added to the charger estimate.

### Full settings page

Version 0.8.2 installs a standalone panel into the existing Venus nginx web
root. Open:

```text
https://<cerbo-address>/gui-v2/voltronic-panel/
```

The panel uses the standard Venus `/websocket-mqtt` endpoint, starts no
additional HTTP service, and exposes live data, all published values, and the
guarded settings below. It confirms a change only after the driver publishes
the inverter read-back.

The optional GUI v2 Device List plugin reads the inverter's own `QPIRI`, `QFLAG`, `QMCHGCR`, and
`QMUCHGCR` responses. Unsupported optional fields remain hidden or read-only.
Writable regular settings include charge limits, charging and output
priorities, output frequency, input range, battery type and voltages, output
mode, PV conditions, operation logic when reported, plus all supported QFLAG
behavior/alarm switches, including standby buzzer and wide AC input range.
Unknown future QFLAG codes are ignored so they cannot prevent telemetry or
connection publication; a malformed optional QFLAG response only hides the
behavior/alarm controls.

Every write is narrowly allowlisted, must receive `(ACK`, and must match a
fresh `QPIRI` or `QFLAG` read-back. The page is read-only unless its
corresponding opt-in is enabled. Factory reset, raw battery charge/discharge
control, battery-voltage calibration, date/time, and explicit EEPROM service
commands are intentionally not exposed as normal settings.

### Current control

The inverter supplies its valid DC current choices through `QMCHGCR` and
`QMUCHGCR`; the driver does not hard-code them. Every write must use a live
choice, receive `(ACK`, and match the following `QPIRI` read-back.

The standard `/Ac/In/CurrentLimit` uses AC amperes. The driver converts it to a
DC utility-charger budget using live AC and battery voltage, configured
efficiency and self-consumption, then selects the highest live `QMUCHGCR`
choice that does not exceed that budget.

For an exact battery-side limit, write the DC extension directly:

```sh
dbus -y com.victronenergy.charger.voltronic_pi30 \
  /Settings/UtilityChargeCurrentLimit SetValue 20
```

The driver formats numeric strings from the Venus `dbus` CLI with the same
units and precision as numeric values. All write checks still apply.

PI30 families use two observed utility-current command forms:
`MUCHGCnnn` and `MUCHGCmnnn`, where `m` is the parallel unit. With
`utility_current_format=auto`, the driver first tries the standard form and,
only after a valid `(NAK`, tries the parallel form and caches the accepted
variant. The confirmed King II accepted `MUCHGC0020` and reported 20.0 A after
read-back verification. The format can also be fixed explicitly to `standard`
or `parallel` in the configuration.

`/Settings/ChargeCurrentLimit` is the total AC+PV charging limit. The inverter
enforces both settings, so actual utility charging cannot exceed either one.

### Mode control

`/Mode` follows the charger convention `1=On`, `4=Off`. Off selects charger
source priority `3` (solar only). Before switching Off, the driver remembers
the current enabled priority and restores it on the next On command.

`enabled_charger_source_priority` is only a restart fallback. It is used when
the service starts while the inverter is already in priority `3`, so there is
no earlier enabled value to restore. Set `0` for utility first, `1` for solar
first, or `2` for solar and utility. Leave it empty to reject an ambiguous On
request instead of guessing. The tested King II confirmed Off to priority 3
and On back to priority 2 with QPIRI read-back.

## Configuration

Start from `config.ini.example`. The essential settings are:

```ini
[serial]
port = /dev/ttyUSB1
baudrate = 2400
timeout = 2.0
command_delay = 0.5

[protocol]
profile = pi30
publish_battery_charging_current = true

[power_estimation]
self_consumption_watts = 70
ac_to_dc_efficiency_percent = 95

[control]
allow_current_limit_writes = false
parallel_unit = 0
utility_current_format = auto
allow_mode_writes = false
enabled_charger_source_priority =
allow_setting_writes = false

[device]
model = Voltronic PI30 Charger
custom_name = Voltronic PI30 Charger
device_instance =
service_name = com.victronenergy.charger.voltronic_pi30
```

Choose an unused charger-class `device_instance` before activation:

```sh
dbus -y | grep 'com.victronenergy.charger' || true
dbus -y SERVICE_NAME /DeviceInstance GetValue
```

Set `allow_current_limit_writes=true`, `allow_mode_writes=true`, and
`allow_setting_writes=true` only when remote control is intentional. Existing
installations retain their configured product/custom/service names because
`install.sh` preserves `config.ini`.

## Fresh installation on Cerbo

Place `dist/dbus-voltronic-charger-0.8.4.tar.gz` in `/data` on the Cerbo.
For a published build you can also download it directly on the GX:

```sh
cd /data
wget -O dbus-voltronic-charger-0.8.4.tar.gz \
  https://raw.githubusercontent.com/stas-dovgodko/dbus-voltronic-charger/main/dist/dbus-voltronic-charger-0.8.4.tar.gz
```

Extract and install the package:

```sh
cd /data
tar -xzf dbus-voltronic-charger-0.8.4.tar.gz
cd dbus-voltronic-charger-0.8.4
chmod +x install.sh activate.sh deactivate.sh uninstall.sh serial-port.sh
./install.sh
```

The installer copies the application to `/data/apps/dbus-voltronic-charger`,
preserves an existing `config.ini`, compiles and enables the GUI v2 plugin when
the Venus plugin compiler is present, and leaves the service inactive. If that
compiler is unavailable, the standard charger page remains usable and the
installer reports that the custom page was skipped.

Edit the installed configuration and run the inquiry/read-back check:

```sh
vi /data/apps/dbus-voltronic-charger/config.ini
cd /data/apps/dbus-voltronic-charger
PYTHONPATH=. /usr/bin/python3 -m voltronic_charger.main \
  --config ./config.ini --once
```

Activate only after the one-shot output identifies `PI30` and prints a valid
parsed status object:

```sh
./activate.sh --confirm-pi30
sleep 8
svstat /service/dbus-voltronic-charger
tail -n 30 /var/log/dbus-voltronic-charger/current
```

## Updating

The installer intentionally refuses to overwrite an active service. Deactivate
the installed version first, then run the new installer:

```sh
cd /data/apps/dbus-voltronic-charger
./deactivate.sh

cd /data/dbus-voltronic-charger-0.8.4
./install.sh

cd /data/apps/dbus-voltronic-charger
./activate.sh --confirm-pi30
sleep 8
dbus -y com.victronenergy.charger.voltronic_pi30 /DriverVersion GetValue
```

The installer creates a timestamped backup and preserves `config.ini`.

## Serial ownership

Ordinary TTYs and by-id/by-path links continue to use the Venus stop/start
helpers for that TTY with a 15-second watchdog. A dedicated alias uses the
saved adapter identity instead. Neither mode restarts global serial-starter.

### Persistent serial-starter exclusion

Version 0.8.3 restores the rule for `port = /dev/voltronic-charger` when the
supervised service starts. Existing installations with the rule below can
update without recreating it. Keep the adapter in its original USB socket.

On a fresh installation, first verify the inverter on its current TTY using
the PI30 check above. Stop the Voltronic service before changing its port.
Set `VOLTRONIC_TTY` to that verified device. The example requires the tested
CH340 adapter and refuses to overwrite an existing saved rule.

```sh
cd /data/apps/dbus-voltronic-charger
VOLTRONIC_TTY=ttyUSB1
(
    set -eu
    props=$(udevadm info --query=property --name="/dev/$VOLTRONIC_TTY")
    echo "$props" | grep -qx 'ID_VENDOR_ID=1a86'
    echo "$props" | grep -qx 'ID_MODEL_ID=7523'
    tag=$(echo "$props" | sed -n 's/^ID_PATH_TAG=//p')
    case "$tag" in ''|*[!A-Za-z0-9_.:+-]*) exit 1 ;; esac
    mkdir -p udev
    set -C
    printf '%s\n' \
      "ACTION==\"add\", SUBSYSTEM==\"tty\", ENV{ID_BUS}==\"usb\", ENV{ID_VENDOR_ID}==\"1a86\", ENV{ID_MODEL_ID}==\"7523\", ENV{ID_PATH_TAG}==\"$tag\", ENV{VE_SERVICE}=\"ignore\", SYMLINK+=\"voltronic-charger\"" \
      > udev/zz-voltronic-charger.rules
)
```

Inspect the saved rule before continuing. An older exclusion-only rule also
needs the final `SYMLINK+="voltronic-charger"` assignment. If an independent
copy exists in `/etc/udev/rules.d`, keep its contents identical to the saved
rule. The driver refuses conflicting files. Set `port = /dev/voltronic-charger`
in the `[serial]` section of `config.ini`, then activate and check:

```sh
./activate.sh --confirm-pi30
sleep 20
ls -l /dev/voltronic-charger
udevadm info -q property -n /dev/voltronic-charger | grep VE_SERVICE
fuser /dev/voltronic-charger
dbus -y com.victronenergy.charger.voltronic_pi30 /Connected GetValue
```

Expect `VE_SERVICE=ignore`, only the driver PID, and `/Connected = 1` after
the inverter answers. Use the configured service name if customized.

The service uses the existing boot hook in `/data/rc.local`. If firmware removed
the rule from `/etc`, it links the saved rule into the
[udev runtime rules directory](https://man7.org/linux/man-pages/man7/udev.7.html)
under `/run` without remounting the root filesystem. It replays an add event
only for a single matching VID, PID and physical path when classification is
missing or stale. A busy port, pending serial-starter activation, wrong alias,
missing rule, or ambiguous device blocks startup. Supervision retries when the
adapter returns. The driver leaves Venus lock files untouched.

Deactivation preserves a dedicated exclusion. Uninstall removes only links
pointing to the application's own rule. Independently copied rules remain
under administrator control. Reconnect the USB adapter after removing an
exclusion to return it to normal probing.

```sh
/data/apps/dbus-voltronic-charger/deactivate.sh
```

Recoverable uninstall:

```sh
/data/apps/dbus-voltronic-charger/uninstall.sh
```

The uninstaller moves the application to a timestamped `.removed.*` directory
instead of recursively deleting it.

## Verification and development

```sh
python3 -m unittest discover -s tests -v
python3 -m compileall -q voltronic_charger
for f in *.sh service/run service/log/run; do sh -n "$f" || exit 1; done
```

The test suite covers protocol framing, generic PI30 identity handling, the
21- and 24-field King II captures, CLI value formatting, dynamic current
capabilities, guarded writes, ACK/NAK handling, QPIRI and QFLAG
verification, mode control, serial pacing, AC/DC publication, mixed-source
protection, custom GUI paths and packaging safety.

## Known limits

- AC input current and power are estimates, not measurements.
- The shared QPIGS fields cannot separate AC and SCC charging currents.
- `/Ac/In/CurrentLimit` is a charger-only AC budget; it does not include loads
  supplied through the inverter AC output.
- The parser rejects QPIGS responses with any field count other than 21 or 24.

See [HANDOFF.md](HANDOFF.md) for captured protocol evidence and remaining live
validation notes.
