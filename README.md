# Apple II as a keyboard and mouse for a Raspberry Pi

Turn an Apple IIe into a working keyboard and mouse for a Raspberry Pi. A small 6502 program on the Apple reads the keyboard and an AppleMouse, and sends everything over a Super Serial Card. A Python script on the Pi turns those bytes into a virtual USB keyboard and mouse, so they work everywhere in Linux: the console, the desktop and in apps.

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
| `a2input.service` | Raspberry Pi | systemd unit that starts the script at boot |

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

1. **Assemble** `serialmouse2.s` in Merlin 8 and save the object code as `KEYMOUSE` (it loads at `$6000`).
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

```
sudo apt install python3-evdev python3-serial
sudo modprobe uinput
sudo systemctl disable --now serial-getty@ttyUSB0
python3 a2input_mouse2.py /dev/ttyUSB0 9600
```

To run without `sudo`, give your user access to uinput and the serial port:

```
echo 'KERNEL=="uinput", GROUP="input", MODE="0660"' | sudo tee /etc/udev/rules.d/99-uinput.rules
sudo usermod -aG input,dialout $USER
# then reboot
```

### Start automatically at boot (Pi)

`a2input.service` runs the script at boot and restarts it if the serial adapter is unplugged. Edit the path, port and user in it, then:

```
sudo cp a2input.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now a2input
```

Check it with `systemctl status a2input`.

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
