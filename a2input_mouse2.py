#!/usr/bin/env python3
"""a2input_mouse2.py - make an Apple II (over a Super Serial Card) act as the Pi's
keyboard + mouse.

Protocol from the Apple (KEYMOUSE):
  - plain characters = keystrokes
  - $1D, key = that key with Ctrl held (Open-Apple on the Apple)
  - $1E, XL, XH, YL, YH, STATUS = mouse report (position relative to 512)
    STATUS bit 7 = button down, bit 0 = Open-Apple held (-> right click)

Usage:  sudo python3 a2input_mouse2.py /dev/ttyUSB0 9600
Needs:  sudo apt install python3-evdev python3-serial
"""
import sys
import serial
from evdev import UInput, ecodes as e

PORT = sys.argv[1] if len(sys.argv) > 1 else "/dev/ttyUSB0"
BAUD = int(sys.argv[2]) if len(sys.argv) > 2 else 9600
MOUSE_START = 30          # $1E marks the start of a mouse packet
CTRL_PREFIX = 29          # $1D: next key is sent with Ctrl (Open-Apple)
MOUSE_SCALE = 8           # bigger = faster pointer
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
    e.KEY_LEFTSHIFT, e.KEY_LEFTCTRL, e.KEY_INSERT}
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


def key(b, ctrl=False):
    """Type one ASCII byte. ctrl=True adds Ctrl (Open-Apple on the Apple)."""
    mods = [e.KEY_LEFTCTRL] if ctrl else []
    if ctrl and chr(b) in "cC":              # Open-Apple+C: copy everywhere
        tap(e.KEY_INSERT, [e.KEY_LEFTCTRL])  # Ctrl+Insert
    elif ctrl and chr(b) in "vV":            # Open-Apple+V: paste everywhere
        tap(e.KEY_INSERT, [e.KEY_LEFTSHIFT])  # Shift+Insert
    elif b in special:
        tap(special[b], mods)
    elif 1 <= b <= 26:                       # Ctrl-A .. Ctrl-Z
        tap(getattr(e, "KEY_" + chr(b + 64)), [e.KEY_LEFTCTRL])
    elif b in keymap:
        code, shift = keymap[b]
        tap(code, mods + ([e.KEY_LEFTSHIFT] if shift else []))


last = None          # last (x, y)
btn_held = None      # BTN_LEFT / BTN_RIGHT while held, else None


def mouse_packet(p):
    """Packet from KEYMOUSE: XL XH YL YH STATUS (after the $1E marker).
    X and Y are measured from 512: the Apple re-centres the mouse after
    every report, so (value - 512) is how far it moved."""
    global btn_held
    x, y, stat = p[0] | (p[1] << 8), p[2] | (p[3] << 8), p[4]
    dx, dy = (x - CENTER) * MOUSE_SCALE, (y - CENTER) * MOUSE_SCALE
    if dx: ui.write(e.EV_REL, e.REL_X, dx)
    if dy: ui.write(e.EV_REL, e.REL_Y, dy)
    pressed = bool(stat & 0x80)          # bit 7 = button down now
    if pressed and btn_held is None:
        # bit 0 = Open-Apple held at the moment of the click -> right button
        btn_held = e.BTN_RIGHT if stat & 0x01 else e.BTN_LEFT
        ui.write(e.EV_KEY, btn_held, 1)
    elif not pressed and btn_held is not None:
        ui.write(e.EV_KEY, btn_held, 0)  # release the same button we pressed
        btn_held = None
    ui.syn()


ser = serial.Serial(PORT, BAUD)
prev = None
ctrl_next = False
print(f"Listening on {PORT} @ {BAUD}. Ctrl-C to quit.")
try:
    while True:
        b = ser.read(1)[0] & 0x7F
        if b == MOUSE_START:
            mouse_packet(ser.read(5))    # 5 raw bytes follow the marker
        elif b == CTRL_PREFIX:
            ctrl_next = True             # Open-Apple: next key gets Ctrl
        elif b == 10 and prev == 13:
            pass                         # ignore SSC auto line-feed after CR
        else:
            key(b, ctrl_next)
            ctrl_next = False
        prev = b
except KeyboardInterrupt:
    pass
finally:
    ui.close()
