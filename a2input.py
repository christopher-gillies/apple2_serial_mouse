#!/usr/bin/env python3
"""a2input.py - make an Apple II (over a Super Serial Card) act as the Pi's
keyboard + mouse.

Protocol from the Apple:
  - plain characters = keystrokes
  - CHR$(30) + "X,Y,B" + CR = mouse report (AppleMouse values, 0-1023)

Usage:  sudo python3 a2input.py /dev/ttyUSB0 9600
Needs:  sudo apt install python3-evdev python3-serial
"""
import sys
import serial
from evdev import UInput, ecodes as e

PORT = sys.argv[1] if len(sys.argv) > 1 else "/dev/ttyUSB0"
BAUD = int(sys.argv[2]) if len(sys.argv) > 2 else 9600
MOUSE_START = 30          # Ctrl-^ marks the start of a mouse line
MOUSE_SCALE = 2           # bigger = faster pointer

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


def mouse(line):
    global last, btn_down
    try:
        x, y, b = (int(v) for v in line.split(","))
    except ValueError:
        return
    if last is not None:
        dx, dy = (x - last[0]) * MOUSE_SCALE, (y - last[1]) * MOUSE_SCALE
        if dx: ui.write(e.EV_REL, e.REL_X, dx)
        if dy: ui.write(e.EV_REL, e.REL_Y, dy)
    last = (x, y)
    pressed = abs(b) in (1, 2)   # AppleMouse: 1/2 = button down now
    if pressed != btn_down:
        ui.write(e.EV_KEY, e.BTN_LEFT, int(pressed))
        btn_down = pressed
    ui.syn()


ser = serial.Serial(PORT, BAUD)
in_mouse, buf, prev = False, "", None
print(f"Listening on {PORT} @ {BAUD}. Ctrl-C to quit.")
try:
    while True:
        b = ser.read(1)[0] & 0x7F
        if in_mouse:
            if b == 13:
                mouse(buf.strip())
                in_mouse, buf = False, ""
            elif b != 10:
                buf += chr(b)
        elif b == MOUSE_START:
            in_mouse = True
        elif b == 10 and prev == 13:
            pass                         # ignore SSC auto line-feed after CR
        else:
            key(b)
        prev = b
except KeyboardInterrupt:
    pass
finally:
    ui.close()
