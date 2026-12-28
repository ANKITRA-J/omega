# E2 digital D- observer at 60 MHz. Idle J, start K, 40 clocks per bit.
# Synchronizer delay leaves the first sample close to mid-cell.
# SYNC and ACK/DATA0 PIDs have no stuffed bits. Return PID in reversed order.
seek 0 1 16
seek 0 0 16
anchor
tick 18
count 16
bit: codec sample 0
unpack
tick 40
loop bit
halt
