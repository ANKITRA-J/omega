# Mode 1. 16 cycles per half-period. TX r0, RX r1.
pin 3 1
pin 1 0
load 0
count 8
pin 3 0 @16
bit:
pin 1 1
out 0 msb pp @15
pin 1 0 @3
in 2 msb @12
loop bit
save 1 @16
pin 3 1
halt
