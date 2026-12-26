# Consume a token, copy its low byte to the pin at the packet's period.
get
adapt 0
reject
count 8
anchor
bit: tick p
out 0 msb pp
loop bit
tick p
pin 0 z
halt
