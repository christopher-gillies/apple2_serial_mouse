# Open-Apple copy and paste in a Linux terminal

## Problem

Linux terminal programs use **Ctrl+Shift+C** for copy and **Ctrl+Shift+V** for paste.
Plain Ctrl+C means "interrupt the program" and plain Ctrl+V means "insert the next key literally".

Right now KEYMOUSE sends plain ASCII and does not report Open-Apple, except to catch Open-Apple+Q, which quits.
Ctrl-V and Ctrl-Shift-V both send `$16`, and `a2input_mouse.py` types that as Ctrl+V.
That byte can never become Ctrl+Shift+V.

## Plan

| Apple keys     | Bytes sent   | Key press on the Pi |
|----------------|--------------|---------------------|
| Ctrl-C         | `$03`        | Ctrl+C (unchanged)  |
| Ctrl-V         | `$16`        | Ctrl+V (unchanged)  |
| Open-Apple + C | `$1D` `$63`  | Ctrl+Shift+C        |
| Open-Apple + V | `$1D` `$76`  | Ctrl+Shift+V        |
| Open-Apple + other key | `$1D` key | that key, typed as normal |
| Open-Apple + Q | (nothing)    | KEYMOUSE quits (unchanged) |

`$1D` is a new prefix byte that means "Open-Apple was held for the next key".
A plain Ctrl-] key also produces `$1D`, so KEYMOUSE stops sending it as a key, the same way it already skips `$1E`.

---

## 1. Apple side: `serialmouse.s`

### Add a constant (next to `MARK`)

```
MARK     EQU   $1E        ; "mouse data follows"
OAKEY    EQU   $1D        ; "Open-Apple key follows"
```

### Replace the key part of `LOOP`

Current:

```
LOOP     LDA   KBD        ; key waiting?
         BPL   MOUSE      ; no -> check mouse
         STA   KBDSTRB    ; clear key flag
         AND   #$7F       ; plain ASCII
         BIT   OAPPLE     ; Open-Apple held?
         BPL   NOTEXIT
         CMP   #'Q'
         BEQ   EXIT
         CMP   #$71       ; 'q'
         BEQ   EXIT
NOTEXIT  CMP   #MARK      ; never send marker as a key
         BEQ   MOUSE
         JSR   SEND
```

New:

```
LOOP     LDA   KBD        ; key waiting?
         BPL   MOUSE      ; no -> check mouse
         STA   KBDSTRB    ; clear key flag
         AND   #$7F       ; plain ASCII
         CMP   #MARK      ; never send marker bytes as keys
         BEQ   MOUSE
         CMP   #OAKEY
         BEQ   MOUSE
         BIT   OAPPLE     ; Open-Apple held?
         BPL   SENDKEY
         CMP   #'Q'
         BEQ   EXIT
         CMP   #$71       ; 'q'
         BEQ   EXIT
         PHA              ; save the key
         LDA   #OAKEY     ; tell the Pi: Open-Apple combo
         JSR   SEND
         PLA              ; get the key back
SENDKEY  JSR   SEND
```

The marker checks now come **before** the Open-Apple check.
That way KEYMOUSE never sends a `$1D` prefix and then drops the key after it.
If that happened, the Pi would treat the next byte, maybe a mouse marker, as the Open-Apple key.

`NOTEXIT` is renamed to `SENDKEY`.
Nothing else jumps to it.

---

## 2. Pi side: `a2input_mouse.py`

### Add a constant (next to `MOUSE_START`)

```python
OA_PREFIX = 0x1D     # KEYMOUSE: next byte was typed with Open-Apple held
```

### Add a handler (after `key()`)

```python
# Open-Apple shortcuts -> terminal-style copy/paste
oa_shortcuts = {
    ord('c'): e.KEY_C, ord('C'): e.KEY_C,
    ord('v'): e.KEY_V, ord('V'): e.KEY_V,
}


def oa_key(b):
    if b in oa_shortcuts:
        tap(oa_shortcuts[b], [e.KEY_LEFTCTRL, e.KEY_LEFTSHIFT])
    else:
        key(b)                           # any other Open-Apple key: type it as normal
```

`KEY_LEFTCTRL` and `KEY_LEFTSHIFT` are already in `all_keys`, so the UInput capabilities don't need to change.

### Update the read loop

```python
        b = ser.read(1)[0] & 0x7F
        if b == MOUSE_START:
            mouse_packet(ser.read(5))    # 5 raw bytes follow the marker
        elif b == OA_PREFIX:
            oa_key(ser.read(1)[0] & 0x7F)
        elif b == 10 and prev == 13:
            pass                         # ignore SSC auto line-feed after CR
        else:
            key(b)
        prev = b
```

---

## Notes

- **Ctrl+Shift+C/V only copy and paste in terminals.**
  In editors and most GUI apps, keep using Ctrl-C and Ctrl-V, the same as on a PC.
- **Ctrl-] stops working as a key.**
  Very few programs use it.
  If you need it later, choose a different prefix byte.
- **More shortcuts are easy to add.**
  Add entries to `oa_shortcuts` on the Pi side.
  For example, Open-Apple+T could open a new terminal tab with Ctrl+Shift+T, once `e.KEY_T` is mapped there.
- **Testing:** Start the Python script, then run KEYMOUSE.
  In a terminal, press Open-Apple+V; it should paste the clipboard.
  Then press Ctrl-C while `sleep 100` is running; it should still stop the command.
