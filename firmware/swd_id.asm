# DP IDCODE read, already in SWD mode. P0 SWDIO, P1 SWCLK.
# Require OK response. P6 is asserted briefly on non-OK.
# Host checks returned parity in E0.TX[7]. No retry, no line reset.
pin 1 low
imm 0xa5
count 8
request: out 0 lsb pp @10
call clock
loop request
pin 0 z @10
call clock
call ack
if 0 0 fail1
call clock
call ack
if 0 1 fail2
call clock
call ack
if 0 1 fail
call clock
call byte
put 1 data rx
call byte
put 2 data rx
call byte
put 3 data rx
call byte
save 0
clear
delay 10
in 0 lsb
call clock
swap
readreg 0
delay 10
call clock
pin 0 low @10
call clock
halt
byte: count 8
bit: delay 10
in 0 lsb
call clock
loop bit
ret
ack: delay 8
ret
clock: pin 1 high @10
pin 1 low @10
ret
fail1: call clock
fail2: call clock
fail: call clock
call clock
pin 6 high @64
halt
