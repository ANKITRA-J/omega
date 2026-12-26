# SPI mode 3, 60 MHz / 30 = 2 MHz. P0 MOSI, P1 SCK, P2 MISO, P3 select.
pin 3 high
pin 0 low
pin 1 high
imm 0xa6
pin 3 low @10
count 8
anchor
bit: tick 15
pin 1 low
out 0 msb pp
tick 15
pin 1 high
in 2 msb
loop bit
delay 12
pin 3 high @12
halt
