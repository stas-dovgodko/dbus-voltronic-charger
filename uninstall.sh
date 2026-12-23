#!/bin/sh
set -eu

APP_NAME="dbus-voltronic-charger"
APP_DIR="/data/apps/$APP_NAME"
GUI_APP_LINK="/data/apps/enabled/$APP_NAME"
PANEL_WEB_ROOT="/var/www/venus/gui-v2/voltronic-panel"

if [ "$(id -u)" -ne 0 ]; then
    echo "Run this uninstaller as root." >&2
    exit 1
fi
if [ ! -d "$APP_DIR" ]; then
    echo "$APP_DIR is not installed."
    exit 0
fi

"$APP_DIR/deactivate.sh"
PYTHONPATH="$APP_DIR" /usr/bin/python3 -c '
from voltronic_charger.serial_port import remove_owned_links
remove_owned_links()
'
if [ -L "$GUI_APP_LINK" ]; then
    actual=$(readlink -f "$GUI_APP_LINK" 2>/dev/null || true)
    expected=$(readlink -f "$APP_DIR" 2>/dev/null || true)
    if [ -n "$expected" ] && [ "$actual" = "$expected" ]; then
        rm -f "$GUI_APP_LINK"
    else
        echo "Leaving foreign GUI application symlink untouched: $GUI_APP_LINK" >&2
    fi
elif [ -e "$GUI_APP_LINK" ]; then
    echo "Leaving foreign GUI application path untouched: $GUI_APP_LINK" >&2
fi

if [ -f "$PANEL_WEB_ROOT/.voltronic-panel" ]; then
    panel_backup="${APP_DIR}.panel.removed.$(date +%Y%m%d-%H%M%S).$$"
    mv "$PANEL_WEB_ROOT" "$panel_backup"
    echo "Standalone panel moved to $panel_backup"
fi

backup="${APP_DIR}.removed.$(date +%Y%m%d-%H%M%S).$$"
mv "$APP_DIR" "$backup"
echo "Uninstalled without deletion. Files and config were moved to:"
echo "$backup"
echo "Rollback: mv '$backup' '$APP_DIR'"

