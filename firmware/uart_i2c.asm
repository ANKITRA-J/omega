# E1 receives one byte from autobaud E0. P5 SDA, P6 SCL.
# Write to 0x52. Wait out clock stretching. RX[1:0] records the ACKs.
pin 5 z
pin 6 z
count 5
sync: seek 4 0 16
seek 4 1 16
loop sync
seek 4 0 16
get
store 0
seek 5 1 16
seek 6 1 16
delay 96
pin 5 low @64
imm 0xa4
call byte
if 5 1 stop
load 0
call byte
stop: pin 6 low @20
pin 5 low @64
delay 40
pin 6 z
seek 6 1 16
delay 64
pin 5 z @64
halt
byte: count 8
bit: pin 6 low @16
out 5 msb od @64
delay 20
pin 6 z
seek 6 1 16
delay 64
loop bit
pin 6 low @16
pin 5 z @64
delay 20
pin 6 z
seek 6 1 16
delay 48
in 5 msb @10
ret
