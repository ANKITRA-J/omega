# E1. Each token provides one byte and one measured bit time.
# Send MSB first, sample on rising edges. Idle-high select, idle-low SCK.
pin 3 high
pin 1 low
# Follow the training transitions so the 65536-cycle queue watchdog
# covers only one payload, even at 9600 baud on a 60 MHz clock.
again: count 5
sync: seek 4 0 16
seek 4 1 16
loop sync
seek 4 0 16
get
adapt 1
reject
count 8
pin 3 low
anchor
bit: out 0 msb pp
tick p
pin 1 high
tick p
pin 1 low
loop bit
pin 3 high
jmp again
