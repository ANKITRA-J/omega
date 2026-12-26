# E0. P4 receives 0x55 followed by one byte. Measure one start pulse.
# Mark only the first pair. SEEK keeps dt while following later edges.
again: wait 4 0 16
wait 4 1 16
adapt 1
reject
count 4
sync: seek 4 0 16
seek 4 1 16
loop sync
seek 4 0 16
anchor
tick p
if 4 1 bad
adapt 0
reject
count 8
bit: tick p
in 4 lsb
loop bit
tick p
if 4 0 bad
put 1 data rx
jmp again
bad: pin 6 high
halt
