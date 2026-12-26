# Independent rolling CRC on the token stream, one byte per trained frame.
# Follow the training byte before waiting to stay inside the queue timeout.
again: count 5
sync: seek 4 0 16
seek 4 1 16
loop sync
seek 4 0 16
get
count 8
bit: codec crc 0
loop bit
jmp again
