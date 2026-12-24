# Arm with P2 high. Send 0x55 and one payload byte, 8N1.
# P6 high selects 57600. P4 reports unsupported width or framing error.
# ELAPSED = observed low width minus one.
pin 4 0
pin 6 0
wait 2 0 4096
wait 2 1 4096
late 950 bad
late 800 slow
late 500 bad
late 380 fast
jmp bad

# After the first high, 0x55 has four more low/high pairs including stop.
fast:
count 4
fast_sync: wait 2 0 4096
wait 2 1 4096
loop fast_sync
count 8
wait 2 0 4096
delay @216
if 2 1 bad
delay @433
fast_bit: in 2 lsb @433
loop fast_bit
if 2 0 bad
save 1
halt

slow:
pin 6 1
count 4
slow_sync: wait 2 0 4096
wait 2 1 4096
loop slow_sync
count 8
wait 2 0 4096
delay @433
if 2 1 bad
delay @867
slow_bit: in 2 lsb @867
loop slow_bit
if 2 0 bad
save 1
halt

bad: pin 4 1
halt
