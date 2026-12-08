# Apple II as a keyboard and mouse for a Raspberry Pi

Turn an Apple IIe into a working keyboard and mouse for a Raspberry Pi. A small 6502 program on the Apple reads the keyboard and an AppleMouse, and sends everything over a Super Serial Card. A Python script on the Pi turns those bytes into a virtual USB keyboard and mouse, so they work everywhere in Linux: the console, the desktop and in apps.

![Apple IIe with its monitor showing the Raspberry Pi desktop, browsing Google in NetSurf, with the AppleMouse beside it](assets/apple2e_setup.jpg)

![Apple IIe typing print('hello apple 2e') into Python in Thonny on the Raspberry Pi](assets/apple2e_python.jpg)

## Hardware

- Apple IIe (64K), ProDOS with BASIC.SYSTEM
- Super Serial Card in **slot 1**, set to 9600 baud
- AppleMouse II card in **slot 4**, with an AppleMouse
- Serial cable from the Super Serial Card to the Pi (a USB serial adapter shows up as `/dev/ttyUSB0`)
- Raspberry Pi running Raspberry Pi OS

## Files

| File | Runs on | What it does |
|---|---|---|
| `serialmouse2.s` | Apple IIe | Merlin 8 source. Reads keys and the mouse, sends them out the serial card |
| `a2input_mouse2.py` | Raspberry Pi | Reads the serial port and creates a virtual keyboard and mouse with uinput |
| `a2input.service` | Raspberry Pi | systemd unit that starts the script at boot (manual setup) |
| `setup.sh` | Raspberry Pi | One-step setup: packages, permissions and the boot service |
| `swap_display_to` | Raspberry Pi | Switch video between HDMI monitors and an HDMI-to-composite converter |

## How it works

### Serial protocol (Apple → Pi, 9600 baud, 8N1)

- **Keys:** sent as plain 7-bit ASCII. Ctrl-letter, Esc, Tab, Delete, Return and the arrow keys are mapped on the Pi.
- **Mouse:** a 6-byte packet, sent only when the mouse moves or the button changes:

  | Byte | Meaning |
  |---|---|
  | `$1E` | Marker: "mouse data follows" |
  | XL, XH | X position (low, high byte) |
  | YL, YH | Y position (low, high byte) |
  | STATUS | Bit 7 = button down, bit 0 = Open-Apple held (right click) |

  After every report the Apple re-centers the mouse at 512,512, so `value - 512` is how far it moved. This keeps the AppleMouse from hitting the edges of its 0–1023 range.

- **Open-Apple + key:** sent as `$1D` followed by the key. The Pi presses Ctrl with that key, so Open-Apple works like Ctrl (or Command on a Mac):
  - Open-Apple + C / V = copy / paste. The Pi sends Ctrl+Insert / Shift+Insert, which work in both desktop apps and most terminals.
- **Open-Apple + click:** right click. The Apple sets bit 0 of the mouse STATUS byte while Open-Apple is held, and the Pi sends a right-button press instead of a left one. (Ctrl + click isn't possible: the IIe can't read Ctrl by itself.)
- `$1E` and `$1D` are never sent as keystrokes, so they can't be mistaken for markers.

### Apple side (`serialmouse2.s`)

- Sets up the Super Serial Card's 6551 serial chip directly (9600 baud, 8N1).
- Polls the keyboard (`$C000`) and the mouse firmware (`READMOUSE`) in one loop.
- Calls the AppleMouse firmware through its entry-point table at `$Cn12`–`$Cn19`. Results come back in the slot's screen holes.
- Takes over Ctrl-Reset so it restarts the program instead of dropping to BASIC (useful with no monitor attached).
- **Open-Apple + Solid-Apple + Q** quits to BASIC and gives Reset back. (Both Apple keys, so plain Open-Apple + Q can still send Ctrl+Q to the Pi.)
- Assembled at `$6000`.

### Pi side (`a2input_mouse2.py`)

- Creates a virtual input device with `python-evdev` / uinput.
- Translates ASCII to Linux key codes (adding Shift and Ctrl as needed).
- Turns mouse packets into relative pointer movement and button events: left click, or right click if Open-Apple was held when the button went down. The same button is released, even if Open-Apple is let go first. `MOUSE_SCALE` sets pointer speed.

## Setup

### Apple IIe: making a boot disk

The boot disk needs four files: `PRODOS`, `BASIC.SYSTEM`, `KEYMOUSE` and `STARTUP`.

1. **Assemble** `serialmouse2.s` in Merlin 8 and save the object code as `KEYMOUSE` (it loads at `$6000`). The STARTUP program below runs the file named `KEYMOUSE`; if you save it under another name, change STARTUP to match.
2. **Format a new disk:** boot a ProDOS disk, run System Utilities (or FILER on older disks), choose Format a Disk and name it, e.g. `/KEYBOOT`.
3. **Copy the system files:** with Copy Files, copy `PRODOS` and `BASIC.SYSTEM` from the ProDOS disk to the new disk.
4. **Copy the program:** copy `KEYMOUSE` from the Merlin disk to the new disk. It keeps its load address. (System Utilities can also copy from a DOS 3.3 disk.)
5. **Create STARTUP:** boot the new disk and type:
   ```
   NEW
   10 PRINT CHR$(7)
   20 PRINT CHR$(4)"BRUN KEYMOUSE"
   SAVE STARTUP
   ```
6. **Test:** power-cycle the Apple. One beep means KEYMOUSE is running.
7. **Back it up:** use Duplicate a Disk, or save an image to the Pi with ADTPro.

How STARTUP works:
- BASIC.SYSTEM automatically runs a BASIC program named `STARTUP` at boot.
- `CHR$(7)` is the bell character (Ctrl-G). Printing it beeps, so you know it booted without a monitor.
- `CHR$(4)` is Ctrl-D. A printed line starting with Ctrl-D is run by ProDOS as a disk command, much like `os.system()` in Python. So line 20 does `BRUN KEYMOUSE`, which loads the program at `$6000` and runs it.

### Raspberry Pi

The original Pi Model B has only two USB ports. You only need a keyboard for setup, so unplug the mouse and use that port for the serial adapter. Once `a2input` is running, the Apple becomes the Pi's keyboard and mouse. Alternatively, enable SSH (`sudo raspi-config` → Interface Options → SSH) and do the setup from another computer.

**Quick setup (recommended)**

`setup.sh` does steps 2–5 below in one go: installs the packages, frees the serial port, sets up uinput permissions and groups, and installs and starts the service with your path, username and port filled in. It also installs the [`swap_display_to`](#switching-between-hdmi-and-composite-swap_display_to) command for switching video to an HDMI-to-composite converter. Run it as your normal user (it asks for your sudo password):

```
sudo apt install git
cd ~
git clone https://github.com/christopher-gillies/apple2_serial_mouse.git
cd apple2_serial_mouse
./setup.sh                  # uses /dev/ttyUSB0
./setup.sh /dev/ttyUSB1     # or name a different port
./setup.sh --uninstall      # remove the service and settings
```

If it says "Permission denied", run `bash setup.sh` instead. No reboot is needed. It's safe to run again.

The manual steps below do the same thing, for reference or troubleshooting.

**1. Download and install**

```
sudo apt install git python3-evdev python3-serial
cd ~
git clone https://github.com/christopher-gillies/apple2_serial_mouse.git
cd apple2_serial_mouse
```

**2. Find the serial port**

```
ls /dev/ttyUSB*
```

Usually `/dev/ttyUSB0`. If yours differs, use that name everywhere below and in `a2input.service`.

**3. Free the port and set permissions**

```
sudo systemctl disable --now serial-getty@ttyUSB0
echo 'SUBSYSTEM=="misc", KERNEL=="uinput", GROUP="input", MODE="0660", OPTIONS+="static_node=uinput"' | sudo tee /etc/udev/rules.d/99-uinput.rules
echo uinput | sudo tee /etc/modules-load.d/uinput.conf
sudo usermod -aG input,dialout $USER
sudo reboot
```

- The first line stops the Linux login prompt from grabbing the port.
- The udev rule lets the `input` group write to `/dev/uinput` (the virtual keyboard/mouse device). The `static_node` part is needed because `/dev/uinput` is created early at boot.
- `modules-load.d` makes sure uinput loads at every boot.
- `usermod` adds you to the `input` (uinput) and `dialout` (serial ports) groups.

After rebooting, check:

```
ls -l /dev/uinput    # should show: root input
groups               # should include: input dialout
```

**4. Test by hand**

Boot the Apple from the KEYMOUSE disk, then on the Pi:

```
cd ~/apple2_serial_mouse
python3 a2input_mouse2.py /dev/ttyUSB0 9600
```

Type on the Apple; the keys should appear on the Pi. Ctrl-C stops it.

**5. Start automatically at boot**

`a2input.service` runs the script at boot and restarts it if the serial adapter is unplugged. This fills in your home folder and username, then installs it:

```
cd ~/apple2_serial_mouse
sed -i "s#/home/cgillies/apple2_serial_mouse#$HOME/apple2_serial_mouse#; s#User=cgillies#User=$USER#" a2input.service
sudo cp a2input.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now a2input
systemctl status a2input
```

It should say **active (running)**.

### Troubleshooting (Pi)

**See the service's errors:**

```
journalctl -u a2input -n 30
```

The status can show "running" even while the script keeps crashing and restarting.

**Check that bytes arrive from the Apple:**

```
sudo systemctl stop a2input
stty -F /dev/ttyUSB0 9600 raw
xxd -c1 /dev/ttyUSB0
```

Type on the Apple; "a" shows as `61`. Ctrl-C to stop, then `sudo systemctl start a2input`. If nothing appears: check KEYMOUSE is running (beep at boot), the port name, and that both ends are at 9600.

**"/dev/uinput cannot be opened for writing":**

`ls -l /dev/uinput` shows `root root`, so the udev rule didn't apply. Temporary fix until the next reboot:

```
sudo chgrp input /dev/uinput
sudo chmod 660 /dev/uinput
```

Permanent fix: use the `static_node` udev rule from step 3 and reboot. If it still shows `root root`, run the service as root instead:

```
sudo sed -i '/^User=/d' /etc/systemd/system/a2input.service
sudo systemctl daemon-reload
sudo systemctl restart a2input
```

### Composite video on the Pi (Apple monitor)

Tested on an original Raspberry Pi Model B (yellow RCA jack) with Raspberry Pi OS using the KMS driver (`dtoverlay=vc4-kms-v3d` in `config.txt`).

**1. Enable composite.** Try `sudo raspi-config` → Display Options → Composite first. Otherwise, by hand:

- In `/boot/firmware/config.txt`: `dtoverlay=vc4-kms-v3d,composite=1`
- On a Pi 4 only, also add `enable_tvout=1` (this disables HDMI).

**2. Fix the cut-off edges (overscan).** CRTs hide the outer edge of the picture, so add black margins. They go in the `video=` setting at the start of `/boot/firmware/cmdline.txt` (NTSC shown):

```
video=Composite-1:720x480@60ie,margin_left=40,margin_right=24,margin_top=16,margin_bottom=16
```

Reboot and adjust the numbers until all text is visible. Bigger = more border on that side.

> **Warning:** `cmdline.txt` must be a **single line**, with settings separated by spaces. The Pi only reads the first line, so a blank line at the top, or `video=` on its own line, makes it silently ignore everything.

Make a backup and strip any blank lines:

```
sudo cp /boot/firmware/cmdline.txt /boot/firmware/cmdline.txt.bak
sudo sed -i '/^\s*$/d' /boot/firmware/cmdline.txt
cat -A /boot/firmware/cmdline.txt    # should be exactly one line ending in $
```

Check what the Pi actually booted with:

```
cat /proc/cmdline    # your video= setting should appear here
```

If `/proc/cmdline` shows a different `video=` than yours, add `disable_fw_kms_setup=1` to `config.txt` so the firmware doesn't insert its own.

Notes:
- Run `mount | grep boot` to find the real boot folder: `/boot/firmware` on newer OS versions, `/boot` on older ones. Editing the wrong one silently does nothing.
- The connector name must match: `ls /sys/class/drm/` should show `card?-Composite-1`.
- Quick console workaround while adjusting: `stty cols 70`.

**3. Readable text.** Choose a bigger console font for the CRT:

```
sudo dpkg-reconfigure console-setup
```

Pick Terminus, 8x16 or larger.

**4. Desktop (optional).** Start it with `sudo systemctl start lightdm`, or set it to start at boot in `sudo raspi-config` → System Options → Boot / Auto Login. On the original Model B (single core, 512 MB), the desktop is very slow. The text console suits the Apple monitor better.

### Switching between HDMI and composite (`swap_display_to`)

For a Pi 5 (or any Pi on Raspberry Pi OS Bookworm) with a cheap HDMI-to-composite converter feeding the Apple monitor. `swap_display_to` switches the Pi between your normal HDMI monitor(s) and the converter with one command.

**Install.** `./setup.sh` installs it for you. To install it on its own, from the repo folder:

```
./swap_display_to --install      # adds /usr/local/bin/swap_display_to (asks for your sudo password)
swap_display_to --uninstall      # removes it
```

**Use.**

```
swap_display_to composite                    # 640x480 @ 60 Hz on the converter's port
swap_display_to composite 720x480            # a different resolution
swap_display_to composite 640x480 HDMI-A-2   # name the port yourself
swap_display_to margins 64 32 16 40          # border: left right top bottom
swap_display_to hdmi                         # back to normal monitors
swap_display_to status                       # show the current setting
```

The script finds the converter's port by its name: most of these converters use a MacroSilicon chip and report `MACROSILICON`. For a different converter, set `CONVERTER_NAME` (for example `CONVERTER_NAME=XYZ swap_display_to composite`) or name the port. If it finds nothing, it uses HDMI-A-1, the micro-HDMI port next to the USB-C power socket. The other HDMI port is turned off, so the converter is the only screen. You can leave a monitor plugged into the other port.

The desktop switches right away. Reboot to switch the text console and boot screen too; the script offers to do that.

If the converter doesn't show a picture at 640x480, try `720x480`.

**What it changes.** Two files, with a `.bak-swap` copy of each saved before every change:

- `/boot/firmware/cmdline.txt`: `composite` adds `video=HDMI-A-2:640x480@60D,margin_left=64,... video=HDMI-A-1:d` (for a converter on HDMI-A-2) and `hdmi` removes it. The `D` forces the converter's port on, in case the converter doesn't report itself to the Pi; the `d` turns the other port off.
- `~/.config/kanshi/config`: the desktop's screen layout, which would otherwise override the boot setting. Your HDMI layout is saved as `config.hdmi` and put back by `swap_display_to hdmi`. The script tells the layout tool (kanshi) to re-read it right away.

**Cut-off edges (margins).** CRTs hide the edges of the picture, so the script shrinks the picture to leave a black border. The default is 64 pixels left, 32 right, 16 top and 40 bottom. To adjust it:

```
swap_display_to margins                  # show the current margins
swap_display_to margins 60 60 20 50      # left right top bottom, in pixels
swap_display_to margins 32               # same on all four sides
swap_display_to margins 0                # no border
swap_display_to margins default          # back to the defaults
```

Bigger numbers mean more border on that side. Margins take effect after a reboot, and the script offers to reboot. Running `swap_display_to composite` again keeps your margins. You can also set them while switching: `swap_display_to composite --margins 60,60,20,50`.

### Changing slots

If the cards are in different slots, update the addresses in `serialmouse2.s`:

- **Serial card in slot n:** registers at `$C088 + n×$10` (data), `+1` (status), `+2` (command), `+3` (control).
- **Mouse card in slot n:** `MROM = $Cn00`, `LDX #$Cn`, `LDY #$n0`, `MVEC DA $Cn00`, and screen holes at `$0478+n`, `$04F8+n`, `$0578+n`, `$05F8+n`, `$0778+n`.

## Hardware repair notes: AppleMouse card Y axis

The mouse card (Apple 670-0030, schematic 050-0101-A) only counted Y while the button was held.

- **Ruled out:** the mouse (clean signals on the scope, and it worked on a IIc), the cable (< 1 ohm per wire), the ribbon to J1, and the slot.
- **Clue:** touching a scope probe to the 74LS74's pin 3 made Y work. The probe's small capacitance was filtering the signal.
- **Cause:** noise/ringing on the Y1 movement line (J1-6 → 74LS74 pin 3 and 68705 pin 15) created false movement pulses.
- **Fix:** a **470 pF ceramic capacitor (marked 471)** from 74LS74 **pin 3 to pin 7** (ground). If needed, 680 pF or 1 nF also work. Don't go above about 1 nF.

| Component side | Solder side |
|---|---|
| ![AppleMouse card component side, with the capacitor added on the 74LS74](assets/mouse_card_front.jpg) | ![AppleMouse card solder side](assets/mouse_card_back.jpg) |

## Debugging tips

- Watch raw bytes on the Pi: `stty -F /dev/ttyUSB0 9600 raw && xxd -c1 /dev/ttyUSB0`
- Test the mouse alone in Applesoft (mouse card in slot 4):
  ```
  10 D$=CHR$(4)
  20 PRINT D$"PR#4":PRINT CHR$(1):PRINT D$"PR#0"
  30 PRINT D$"IN#4":INPUT "";X,Y,B:PRINT D$"IN#0"
  40 PRINT X,Y,B
  50 GOTO 30
  ```

## References

- Apple IIe Technical Reference Manual
- Super Serial Card Installation and Operating Manual
- AppleMouse II firmware: Apple II Technical Notes (Mouse series)
- Apple II Mouse Board schematic 050-0101-A

## License

MIT. See [LICENSE](LICENSE). Use, copy, change and share it freely, including the code, the 6502 source and the photos.
