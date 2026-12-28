# Wait two input falling edges before the 65536-cycle queue watchdog.
pin 3 high
pin 1 low
seek 5 0 16
seek 5 1 16
seek 5 0 16
get
count 8
pin 3 low
anchor
bit: out 0 msb pp
tick 30
pin 1 high
tick 30
pin 1 low
loop bit
pin 3 high @12
halt
