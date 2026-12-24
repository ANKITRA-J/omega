# Mode 0. 16 cycles per half-period. TX r0, RX r1.
pin 3 1
pin 1 0
load 0
count 8
pin 3 0 @16
bit:
out 0 msb pp @14
pin 1 1 @3
in 2 msb @13
pin 1 0
loop bit
save 1 @16
pin 3 1
halt
