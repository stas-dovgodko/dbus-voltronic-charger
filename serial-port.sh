#!/bin/sh
set -eu

APP_DIR="/data/apps/dbus-voltronic-charger"
CONFIG="$APP_DIR/config.ini"
ACTION="${1:-}"

case "$ACTION" in
    acquire)
        HELPER="/opt/victronenergy/serial-starter/stop-tty.sh"
        ;;
    release)
        HELPER="/opt/victronenergy/serial-starter/start-tty.sh"
        ;;
    *)
        echo "Usage: $0 acquire|release" >&2
        exit 2
        ;;
esac

DEVICE=$(
    PYTHONPATH="$APP_DIR" /usr/bin/python3 -c '
import os
import re
import sys
from voltronic_charger.config import load_config
from voltronic_charger.serial_port import prepare_dedicated_port

port = load_config(sys.argv[1]).serial.port
if prepare_dedicated_port(port, sys.argv[2]):
    print("dedicated")
    sys.exit(0)
resolved = os.path.realpath(port)
if not re.fullmatch(r"/dev/tty(?:USB|ACM|S)[0-9]+", resolved):
    raise SystemExit("Unsupported serial device: {}".format(port))
print(os.path.basename(resolved))
' "$CONFIG" "$ACTION"
)

case "$DEVICE" in
    dedicated) exit 0 ;;
    tty*) ;;
    *) exit 1 ;;
esac

if [ ! -x "$HELPER" ]; then
    echo "Missing Venus serial-starter helper: $HELPER" >&2
    exit 1
fi

"$HELPER" "$DEVICE" &
helper_pid=$!

(
    sleep 15
    if kill -0 "$helper_pid" 2>/dev/null; then
        echo "serial-starter helper timed out for $DEVICE" >&2
        kill "$helper_pid" 2>/dev/null || true
        sleep 1
        kill -9 "$helper_pid" 2>/dev/null || true
    fi
) &
watchdog_pid=$!

if wait "$helper_pid"; then
    helper_rc=0
else
    helper_rc=$?
fi

kill "$watchdog_pid" 2>/dev/null || true
wait "$watchdog_pid" 2>/dev/null || true

if [ "$helper_rc" -ne 0 ]; then
    echo "serial-starter helper failed for $DEVICE with status $helper_rc" >&2
    exit "$helper_rc"
fi

echo "Serial port $DEVICE: $ACTION complete"
