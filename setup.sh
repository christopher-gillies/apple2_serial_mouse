#!/usr/bin/env bash
# setup.sh - set up a Raspberry Pi to use an Apple IIe (running KEYMOUSE)
# as its keyboard and mouse over a USB serial adapter.
#
# Usage (run as your normal user, from the repo folder):
#   ./setup.sh                 # uses /dev/ttyUSB0
#   ./setup.sh /dev/ttyUSB1    # or name the port
#   ./setup.sh --uninstall     # remove the service and settings
#
# It will ask for your sudo password.

set -euo pipefail

BAUD=9600
SERVICE=a2input
REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SCRIPT_NAME="${A2_SCRIPT:-a2input_mouse2.py}"   # override: A2_SCRIPT=other.py ./setup.sh
SCRIPT="$REPO_DIR/$SCRIPT_NAME"
RUN_USER="${SUDO_USER:-$USER}"
UDEV_RULE=/etc/udev/rules.d/99-uinput.rules
MODULES_CONF=/etc/modules-load.d/uinput.conf
UNIT_FILE=/etc/systemd/system/$SERVICE.service

say() { printf '\n==> %s\n' "$*"; }

if [[ "$RUN_USER" == "root" ]]; then
    echo "Run this as your normal user (not with sudo); it calls sudo itself."
    exit 1
fi

# ---------- uninstall ----------
if [[ "${1:-}" == "--uninstall" ]]; then
    say "Removing the $SERVICE service and uinput settings"
    sudo systemctl disable --now "$SERVICE" 2>/dev/null || true
    sudo rm -f "$UNIT_FILE" "$UDEV_RULE" "$MODULES_CONF"
    [[ -L /usr/local/bin/swap_display_to ]] && sudo rm -f /usr/local/bin/swap_display_to
    sudo systemctl daemon-reload
    echo "Done. (Group memberships and the serial login prompt were left as they are.)"
    exit 0
fi

PORT="${1:-/dev/ttyUSB0}"
PORT_NAME="$(basename "$PORT")"

# ---------- checks ----------
if [[ ! -f "$SCRIPT" ]]; then
    echo "Can't find $SCRIPT. Run this from the apple2_serial_mouse folder."
    exit 1
fi

if [[ ! -e "$PORT" ]]; then
    echo "Serial port $PORT not found. Plug in the USB serial adapter."
    echo "Ports found:"
    ls /dev/ttyUSB* /dev/ttyACM* 2>/dev/null || echo "  (none)"
    echo "Then run: ./setup.sh /dev/<port>"
    exit 1
fi

# ---------- 1. packages ----------
say "Installing Python packages"
sudo apt-get update -qq
sudo apt-get install -y python3-evdev python3-serial

# ---------- 2. free the serial port ----------
say "Stopping the login prompt on $PORT_NAME"
sudo systemctl disable --now "serial-getty@$PORT_NAME" 2>/dev/null || true

# ---------- 3. uinput permissions ----------
say "Setting up uinput (virtual keyboard/mouse) permissions"
echo 'SUBSYSTEM=="misc", KERNEL=="uinput", GROUP="input", MODE="0660", OPTIONS+="static_node=uinput"' \
    | sudo tee "$UDEV_RULE" >/dev/null
echo uinput | sudo tee "$MODULES_CONF" >/dev/null
sudo modprobe uinput
sudo udevadm control --reload-rules
sudo udevadm trigger --subsystem-match=misc 2>/dev/null || true
# Apply right away too, so no reboot is needed now.
sudo chgrp input /dev/uinput
sudo chmod 660 /dev/uinput

# ---------- 4. groups ----------
say "Adding $RUN_USER to the input and dialout groups"
sudo usermod -aG input,dialout "$RUN_USER"

# ---------- 5. service ----------
say "Installing the $SERVICE service"
DEVICE_UNIT="$(systemd-escape -p --suffix=device "$PORT")"
sudo tee "$UNIT_FILE" >/dev/null <<EOF
[Unit]
Description=Apple II keyboard and mouse over serial
After=$DEVICE_UNIT
Wants=$DEVICE_UNIT

[Service]
ExecStart=/usr/bin/python3 $SCRIPT $PORT $BAUD
User=$RUN_USER
Restart=always
RestartSec=2

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable "$SERVICE"
sudo systemctl restart "$SERVICE"

# ---------- 6. display switcher ----------
say "Installing the swap_display_to command"
chmod +x "$REPO_DIR/swap_display_to"
sudo ln -sf "$REPO_DIR/swap_display_to" /usr/local/bin/swap_display_to

# ---------- done ----------
sleep 2
say "Status"
systemctl --no-pager --lines=5 status "$SERVICE" || true

cat <<EOF

Setup complete.
  Port:     $PORT at $BAUD baud
  Script:   $SCRIPT
  Service:  $SERVICE (starts at boot)

Boot the Apple from the KEYMOUSE disk and start typing.
Useful commands:
  journalctl -u $SERVICE -n 30     # recent log / errors
  sudo systemctl restart $SERVICE  # restart after changes
  swap_display_to composite        # switch video to an HDMI-to-composite converter
  swap_display_to hdmi             # switch back to HDMI monitors
  ./setup.sh --uninstall           # remove everything
EOF
