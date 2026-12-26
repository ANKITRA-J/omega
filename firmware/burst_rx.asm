# Train once, then decode eight contiguous 8N1 bytes at the measured period.
wait 4 0 16
wait 4 1 16
adapt 0
reject
count 4
sync: seek 4 0 16
seek 4 1 16
loop sync
call octet
call octet
call octet
call octet
call octet
call octet
call octet
call octet
halt

octet: seek 4 0 16
anchor
adapt 1
reject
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
put 2 data rx
ret
bad: pin 6 high @64
halt
