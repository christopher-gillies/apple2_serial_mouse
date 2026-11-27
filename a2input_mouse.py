#!/usr/bin/env python3
"""a2input_mouse.py - make an Apple II (over a Super Serial Card) act as the Pi's
keyboard + mouse.

Protocol from the Apple (KEYMOUSE):
  - plain characters = keystrokes
  - $1E, XL, XH, YL, YH, STATUS = mouse report (position relative to 512)

Usage:  sudo python3 a2input_mouse.py /dev/ttyUSB0 9600
Needs:  sudo apt install python3-evdev python3-serial
"""
import sys
import serial
from evdev import UInput, ecodes as e

PORT = sys.argv[1] if len(sys.argv) > 1 else "/dev/ttyUSB0"
BAUD = int(sys.argv[2]) if len(sys.argv) > 2 else 9600
MOUSE_START = 30          # $1E marks the start of a mouse packet
MOUSE_SCALE = 10           # bigger = faster pointer
CENTER = 512              # KEYMOUSE re-centres the mouse here

# ---- ASCII -> (keycode, needs_shift) ----
keymap = {}
for c in "abcdefghijklmnopqrstuvwxyz":
    code = getattr(e, "KEY_" + c.upper())
    keymap[ord(c)] = (code, False)
    keymap[ord(c.upper())] = (code, True)
for d in "1234567890":
    keymap[ord(d)] = (getattr(e, "KEY_" + d), False)
for s, d in zip("!@#$%^&*()", "1234567890"):
    keymap[ord(s)] = (getattr(e, "KEY_" + d), True)
punct = {
    " ": ("SPACE", 0), "-": ("MINUS", 0), "_": ("MINUS", 1), "=": ("EQUAL", 0),
    "+": ("EQUAL", 1), "[": ("LEFTBRACE", 0), "{": ("LEFTBRACE", 1),
    "]": ("RIGHTBRACE", 0), "}": ("RIGHTBRACE", 1), "\\": ("BACKSLASH", 0),
    "|": ("BACKSLASH", 1), ";": ("SEMICOLON", 0), ":": ("SEMICOLON", 1),
    "'": ("APOSTROPHE", 0), '"': ("APOSTROPHE", 1), ",": ("COMMA", 0),
    "<": ("COMMA", 1), ".": ("DOT", 0), ">": ("DOT", 1), "/": ("SLASH", 0),
    "?": ("SLASH", 1), "`": ("GRAVE", 0), "~": ("GRAVE", 1),
}
for ch, (name, sh) in punct.items():
    keymap[ord(ch)] = (getattr(e, "KEY_" + name), bool(sh))

# Apple IIe special keys (arrows share codes with Ctrl-H/U/J/K)
special = {13: e.KEY_ENTER, 27: e.KEY_ESC, 9: e.KEY_TAB, 127: e.KEY_BACKSPACE,
           8: e.KEY_LEFT, 21: e.KEY_RIGHT, 10: e.KEY_DOWN, 11: e.KEY_UP}

all_keys = {k for k, _ in keymap.values()} | set(special.values()) | {
    e.KEY_LEFTSHIFT, e.KEY_LEFTCTRL}
caps = {
    e.EV_KEY: sorted(all_keys) + [e.BTN_LEFT, e.BTN_RIGHT],
    e.EV_REL: [e.REL_X, e.REL_Y],
}
ui = UInput(caps, name="Apple II serial input")


def tap(code, mods=()):
    for m in mods:
        ui.write(e.EV_KEY, m, 1)
    ui.write(e.EV_KEY, code, 1)
    ui.write(e.EV_KEY, code, 0)
    for m in reversed(mods):
        ui.write(e.EV_KEY, m, 0)
    ui.syn()


def key(b):
    if b in special:
        tap(special[b])
    elif 1 <= b <= 26:                       # Ctrl-A .. Ctrl-Z
        tap(getattr(e, "KEY_" + chr(b + 64)), [e.KEY_LEFTCTRL])
    elif b in keymap:
        code, shift = keymap[b]
        tap(code, [e.KEY_LEFTSHIFT] if shift else [])


last = None          # last (x, y)
btn_down = False


def mouse_packet(p):
    """Packet from KEYMOUSE: XL XH YL YH STATUS (after the $1E marker).
    X and Y are measured from 512: the Apple re-centres the mouse after
    every report, so (value - 512) is how far it moved."""
    global btn_down
    x, y, stat = p[0] | (p[1] << 8), p[2] | (p[3] << 8), p[4]
    dx, dy = (x - CENTER) * MOUSE_SCALE, (y - CENTER) * MOUSE_SCALE
    if dx: ui.write(e.EV_REL, e.REL_X, dx)
    if dy: ui.write(e.EV_REL, e.REL_Y, dy)
    pressed = bool(stat & 0x80)          # bit 7 = button down now
    if pressed != btn_down:
        ui.write(e.EV_KEY, e.BTN_LEFT, int(pressed))
        btn_down = pressed
    ui.syn()


ser = serial.Serial(PORT, BAUD)
prev = None
print(f"Listening on {PORT} @ {BAUD}. Ctrl-C to quit.")
try:
    while True:
        b = ser.read(1)[0] & 0x7F
        if b == MOUSE_START:
            mouse_packet(ser.read(5))    # 5 raw bytes follow the marker
        elif b == 10 and prev == 13:
            pass                         # ignore SSC auto line-feed after CR
        else:
            key(b)
        prev = b
except KeyboardInterrupt:
    pass
finally:
    ui.close()