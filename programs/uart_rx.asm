# P2 must idle high. Result in r1. P4 flags framing error.
pin 4 0
count 8
wait 2 0 4096
delay @216
if 2 1 bad
delay @433
bit:
in 2 lsb @433
loop bit
if 2 0 bad
save 1
halt
bad: pin 4 1
halt
