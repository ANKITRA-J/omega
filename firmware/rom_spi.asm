# One 1-Wire device on open drain P0. READ ROM -> SPI (P1 CLK P2 MOSI P3 CSn).
# 60 MHz. The host checks the reflected CRC-8 of the eight returned bytes.
pin 3 high
pin 1 low
pin 0 low
count 8
reset: delay 3650
loop reset
pin 0 z
delay 4050
if 0 1 absent
count 7
recovery: delay 3700
loop recovery
imm 0x33
count 8
command: pin 0 low
delay 355
out 0 lsb od
delay 3300
pin 0 z
delay 520
loop command
call receive
save 0
call receive
save 1
call receive
save 2
call receive
save 3
call receive
save 4
call receive
save 5
call receive
save 6
call receive
save 7
pin 3 low
load 0
call send
load 1
call send
load 2
call send
load 3
call send
load 4
call send
load 5
call send
load 6
call send
load 7
call send
pin 3 high @20
halt
absent: pin 6 high @64
halt
receive: count 8
read_bit: pin 0 low @64
pin 0 z
delay 644
in 0 lsb
delay 3460
loop read_bit
ret
send: count 8
emit: out 2 msb pp @30
pin 1 high @30
pin 1 low
loop emit
ret
