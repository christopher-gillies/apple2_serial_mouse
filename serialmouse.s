* KEYMOUSE - keyboard + AppleMouse out the serial card
* Merlin 8 source. Pairs with a2input_mouse.py on the Pi.
*
* Serial: Super Serial Card, slot 1, 9600 baud 8N1
* Mouse:  AppleMouse card, slot 4
*
* Keys are sent as plain ASCII.
* Mouse packet: $1E, XL, XH, YL, YH, STATUS
*   X/Y are measured from 512; the mouse is re-centred
*   after every report, so (value - 512) = movement.
*   STATUS bit 7 = button down.
* Open-Apple + Q quits to BASIC.
* Ctrl-Reset restarts the program.

KBD      EQU   $C000      ; keyboard data
KBDSTRB  EQU   $C010      ; clear key flag
OAPPLE   EQU   $C061      ; Open-Apple key: bit 7 = held
ACIADAT  EQU   $C098      ; serial data
ACIASTAT EQU   $C099      ; serial status
ACIACMD  EQU   $C09A      ; serial command
ACIACTL  EQU   $C09B      ; serial control
RESETV   EQU   $3F2       ; reset address
SETPWRC  EQU   $FB6F      ; ROM: set check byte
BASIC    EQU   $3D0       ; return-to-BASIC address

MROM     EQU   $C400      ; mouse card ROM, slot 4
SETMOUSE EQU   $12        ; firmware table offsets
READMOUS EQU   $14
POSMOUSE EQU   $16
INITMOUS EQU   $19
MOUXL    EQU   $047C      ; mouse screen holes, slot 4
MOUYL    EQU   $04FC
MOUXH    EQU   $057C
MOUYH    EQU   $05FC
MOUSTAT  EQU   $077C
MARK     EQU   $1E        ; "mouse data follows"

         ORG   $6000

INIT     LDA   #$1E       ; 9600 baud, 8N1
         STA   ACIACTL
         LDA   #$0B       ; no parity, no IRQs
         STA   ACIACMD

         LDA   #<INIT     ; Reset -> INIT
         STA   RESETV
         LDA   #>INIT
         STA   RESETV+1
         JSR   SETPWRC

         LDY   #INITMOUS  ; reset the mouse
         JSR   MCALL
         LDA   #$01       ; mouse on, no interrupts
         LDY   #SETMOUSE
         JSR   MCALL
         JSR   CENTER     ; start in the middle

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

MOUSE    LDY   #READMOUS  ; read mouse
         JSR   MCALL
         LDA   MOUSTAT
         AND   #$20       ; moved?
         BNE   SENDM
         LDA   MOUSTAT
         AND   #$C0       ; button now/before
         BEQ   LOOP       ; up, was up
         CMP   #$C0
         BEQ   LOOP       ; down, was down
SENDM    LDA   #MARK
         JSR   SEND
         LDA   MOUXL
         JSR   SEND
         LDA   MOUXH
         JSR   SEND
         LDA   MOUYL
         JSR   SEND
         LDA   MOUYH
         JSR   SEND
         LDA   MOUSTAT
         JSR   SEND
         JSR   CENTER     ; back to the middle
         JMP   LOOP

* quit: give Reset back to BASIC, turn mouse off
EXIT     LDA   #<BASIC
         STA   RESETV
         LDA   #>BASIC
         STA   RESETV+1
         JSR   SETPWRC
         LDA   #$00       ; mouse off
         LDY   #SETMOUSE
         JSR   MCALL
         JMP   BASIC

* put the mouse back at 512,512 ($0200)
CENTER   LDA   #$00
         STA   MOUXL
         STA   MOUYL
         LDA   #$02
         STA   MOUXH
         STA   MOUYH
         LDY   #POSMOUSE
         JSR   MCALL
         RTS

* send A out the serial port
SEND     PHA              ; save the byte
SWAIT    LDA   ACIASTAT
         AND   #$10       ; ready to send?
         BEQ   SWAIT
         PLA              ; get the byte back
         STA   ACIADAT
         RTS

* call mouse firmware: Y = table offset, A = parameter
MCALL    PHA              ; save parameter
         LDA   MROM,Y     ; routine address, low byte
         STA   MVEC
         PLA              ; get parameter back
         LDX   #$C4       ; firmware wants $Cn in X
         LDY   #$40       ; and $n0 in Y
         JMP   (MVEC)     ; routine's RTS returns to caller
MVEC     DA    $C400      ; jump address (high byte = slot page)