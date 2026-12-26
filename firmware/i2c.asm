# Controller write to 7-bit 0x52, byte 0x6d. P0 SDA, P1 SCL.
# Observe released SCL before every high interval. Abort on NACK.
pin 0 z
pin 1 z
wait 1 1 16
wait 0 1 16
delay 64
pin 0 low @60
imm 0xa4
call octet
if 0 1 stop
imm 0x6d
call octet
stop: pin 1 low @8
pin 0 low @64
delay 16
pin 1 z
wait 1 1 16
delay 60
pin 0 z @64
halt
octet: count 8
bit: pin 1 low @8
out 0 msb od @64
delay 18
pin 1 z
wait 1 1 16
delay 56
loop bit
pin 1 low @8
pin 0 z @64
delay 18
pin 1 z
wait 1 1 16
delay 48
in 0 msb @10
ret
