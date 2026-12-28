# P5 PS/2 clock, P4 data. Receive one device frame on falling edges.
# Two control paths remember running parity. P6 marks bad framing.
seek 5 0 16
if 4 1 bad
count 8
even: seek 5 1 16
seek 5 0 16
in 4 lsb
if 4 1 to_odd
loop even
jmp check_even
to_odd: loop odd
jmp check_odd
odd: seek 5 1 16
seek 5 0 16
in 4 lsb
if 4 1 to_even
loop odd
jmp check_odd
to_even: loop even
check_even: seek 5 1 16
seek 5 0 16
if 4 0 bad
jmp stop
check_odd: seek 5 1 16
seek 5 0 16
if 4 1 bad
stop: seek 5 1 16
seek 5 0 16
if 4 0 bad
put 1 data rx
halt
bad: pin 6 high @64
halt
