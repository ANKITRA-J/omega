# 115,200 baud 8N1 at 60 MHz. One byte, LSB first, on P0.
imm 0xa6
pin 0 high
count 8
anchor
tick 521
pin 0 low
bit: tick 521
out 0 lsb pp
loop bit
tick 521
pin 0 high
tick 521
halt
