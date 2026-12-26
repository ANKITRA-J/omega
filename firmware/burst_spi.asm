# The initial seeks bound the queue wait even at 9600 baud.
pin 3 high
pin 1 low
count 5
sync: seek 4 0 16
seek 4 1 16
loop sync
seek 4 0 16
call octet
call octet
call octet
call octet
call octet
call octet
call octet
call octet
halt

octet: get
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
pin 3 high @12
ret
