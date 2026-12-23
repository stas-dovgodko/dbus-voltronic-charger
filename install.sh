#!/bin/sh
set -eu

APP_NAME="dbus-voltronic-charger"
APP_DIR="/data/apps/$APP_NAME"
SERVICE_LINK="/service/$APP_NAME"
GUI_APP_LINK="/data/apps/enabled/$APP_NAME"
PANEL_WEB_ROOT="/var/www/venus/gui-v2/voltronic-panel"
SOURCE_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)

if [ "$(id -u)" -ne 0 ]; then
    echo "Run this installer as root on the Cerbo." >&2
    exit 1
fi

if [ ! -x /usr/bin/python3 ]; then
    echo "/usr/bin/python3 is required; this Venus OS image is not compatible." >&2
    exit 1
fi

if ! /usr/bin/python3 -c 'import serial' >/dev/null 2>&1; then
    echo "Python module 'serial' (pyserial) is missing." >&2
    echo "No package installation was attempted. Stop and report the Venus OS version." >&2
    exit 1
fi

is_owned_service_link() {
    [ -L "$SERVICE_LINK" ] || return 1
    actual=$(readlink -f "$SERVICE_LINK" 2>/dev/null || true)
    expected=$(readlink -f "$APP_DIR/service" 2>/dev/null || true)
    [ -n "$expected" ] && [ "$actual" = "$expected" ]
}

if [ -e "$SERVICE_LINK" ] || [ -L "$SERVICE_LINK" ]; then
    if is_owned_service_link; then
        echo "Service is installed. Run $APP_DIR/deactivate.sh before updating." >&2
    else
        echo "Foreign service path exists; refusing to touch it: $SERVICE_LINK" >&2
    fi
    exit 1
fi

if [ "$SOURCE_DIR" != "$APP_DIR" ]; then
    if [ -d "$APP_DIR" ]; then
        backup="${APP_DIR}.backup.$(date +%Y%m%d-%H%M%S).$$"
        cp -R "$APP_DIR" "$backup"
        echo "Existing installation backed up to $backup"
    fi

    mkdir -p "$APP_DIR/voltronic_charger" "$APP_DIR/tests" \
        "$APP_DIR/service/log" "$APP_DIR/gui-v2" "$APP_DIR/panel" \
        "$APP_DIR/gui-v2-source/VoltronicCharger"
    for file in "$SOURCE_DIR"/voltronic_charger/*.py; do
        cp "$file" "$APP_DIR/voltronic_charger/"
    done
    for file in "$SOURCE_DIR"/tests/*.py; do
        cp "$file" "$APP_DIR/tests/"
    done
    cp "$SOURCE_DIR/README.md" "$APP_DIR/README.md"
    cp "$SOURCE_DIR/LICENSE" "$APP_DIR/LICENSE"
    cp "$SOURCE_DIR/pyproject.toml" "$APP_DIR/pyproject.toml"
    cp "$SOURCE_DIR/config.ini.example" "$APP_DIR/config.ini.example"
    cp "$SOURCE_DIR/install.sh" "$APP_DIR/install.sh"
    cp "$SOURCE_DIR/activate.sh" "$APP_DIR/activate.sh"
    cp "$SOURCE_DIR/deactivate.sh" "$APP_DIR/deactivate.sh"
    cp "$SOURCE_DIR/uninstall.sh" "$APP_DIR/uninstall.sh"
    cp "$SOURCE_DIR/serial-port.sh" "$APP_DIR/serial-port.sh"
    cp "$SOURCE_DIR/service/run" "$APP_DIR/service/run"
    cp "$SOURCE_DIR/panel/index.html" "$APP_DIR/panel/index.html"
    cp "$SOURCE_DIR/gui-v2-source/VoltronicCharger/VoltronicCharger.qml" \
        "$APP_DIR/gui-v2-source/VoltronicCharger/VoltronicCharger.qml"
    if [ -f "$SOURCE_DIR/gui-v2/VoltronicCharger.json" ]; then
        cp "$SOURCE_DIR/gui-v2/VoltronicCharger.json" "$APP_DIR/gui-v2/"
    fi
    cp "$SOURCE_DIR/service/log/run" "$APP_DIR/service/log/run"
fi

if [ ! -f "$APP_DIR/config.ini" ]; then
    cp "$APP_DIR/config.ini.example" "$APP_DIR/config.ini"
    echo "Created $APP_DIR/config.ini"
else
    echo "Preserved existing $APP_DIR/config.ini"
fi

install_web_panel() {
    if [ -d "/var/www/venus/gui-v2" ] \
        && mkdir -p "$PANEL_WEB_ROOT" 2>/dev/null \
        && cp -R "$APP_DIR/panel/." "$PANEL_WEB_ROOT/"; then
        touch "$PANEL_WEB_ROOT/.voltronic-panel"
        echo "Installed standalone panel at /gui-v2/voltronic-panel/."
    else
        echo "Existing Venus web root is unavailable; standalone panel was not installed." >&2
    fi
}

install_web_panel

install_gui_v2_plugin() {
    compiler="/opt/victronenergy/gui-v2/gui-v2-plugin-compiler.py"
    plugin_source="$APP_DIR/gui-v2-source/VoltronicCharger"
    plugin_json="$plugin_source/VoltronicCharger.json"
    plugin_output="$APP_DIR/gui-v2/VoltronicCharger.json"

    if [ -f "$compiler" ] && [ -x /usr/bin/python3 ]; then
        if (cd "$plugin_source" && /usr/bin/python3 "$compiler" \
            --name VoltronicCharger \
            --version 0.8.4 \
            --min-required-version v1.2.13 \
            --devicelist 0xF0A2 VoltronicCharger.qml "Voltronic inverter settings"); then
            cp "$plugin_json" "$plugin_output"
        elif [ ! -f "$plugin_output" ]; then
            echo "GUI v2 plugin compilation failed." >&2
        fi
    elif [ ! -f "$plugin_output" ]; then
        echo "GUI v2 plugin compiler is unavailable on this Venus OS image." >&2
    fi

    if [ ! -f "$plugin_output" ]; then
        echo "The generic charger page remains available without the custom page." >&2
        return
    fi

    mkdir -p /data/apps/enabled
    if [ -e "$GUI_APP_LINK" ] && [ ! -L "$GUI_APP_LINK" ]; then
        echo "Leaving foreign GUI application path untouched: $GUI_APP_LINK" >&2
        return
    fi
    if [ -L "$GUI_APP_LINK" ]; then
        if [ "$(readlink -f "$GUI_APP_LINK")" != "$(readlink -f "$APP_DIR")" ]; then
            echo "Leaving foreign GUI application symlink untouched: $GUI_APP_LINK" >&2
            return
        fi
    else
        ln -s "$APP_DIR" "$GUI_APP_LINK"
    fi
    echo "Installed the GUI v2 Voltronic Device List plugin."
}

install_gui_v2_plugin

chmod 755 "$APP_DIR/install.sh" "$APP_DIR/activate.sh" \
    "$APP_DIR/deactivate.sh" "$APP_DIR/uninstall.sh" \
    "$APP_DIR/serial-port.sh" \
    "$APP_DIR/service/run" "$APP_DIR/service/log/run"
touch "$APP_DIR/service/down"

echo "Installed files under $APP_DIR"
echo "The service is NOT active."
echo "Next: set an unused device_instance in config.ini and run activate.sh."
