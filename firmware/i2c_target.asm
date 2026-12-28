# Single-register target at 0x52. Required transaction:
# START, A4, value, repeated START, A5, read back value, NACK, STOP.
# P0 SDA and P1 SCL are open drain. Do not acknowledge other addresses.
seek 0 0 16
if 1 0 reject_frame
call address
if 0 1 reject_frame
call ack
count 8
data: seek 1 1 16
in 0 msb
seek 1 0 16
loop data
swap
# Hold SCL low for at least 600 clocks before the data ACK.
pin 1 low
pin 0 low
delay 600
pin 1 z
call ack_high
seek 1 1 16
seek 0 0 16
if 1 0 reject_frame
call address
if 0 0 reject_frame
call ack
count 8
reply: out 0 msb od
seek 1 1 16
seek 1 0 16
loop reply
pin 0 z
seek 1 1 16
in 0 msb
seek 1 0 16
seek 1 1 16
seek 0 1 16
halt

# Match the first seven address bits on actual rising edges, then await R/W.
address: seek 1 0 16
seek 1 1 16
if 0 0 reject_frame
seek 1 0 16
seek 1 1 16
if 0 1 reject_frame
seek 1 0 16
seek 1 1 16
if 0 0 reject_frame
seek 1 0 16
seek 1 1 16
if 0 1 reject_frame
seek 1 0 16
seek 1 1 16
if 0 1 reject_frame
seek 1 0 16
seek 1 1 16
if 0 0 reject_frame
seek 1 0 16
seek 1 1 16
if 0 1 reject_frame
seek 1 0 16
seek 1 1 16
ret

ack: seek 1 0 16
pin 0 low
ack_high: seek 1 1 16
seek 1 0 16
pin 0 z
ret
reject_frame: halt
