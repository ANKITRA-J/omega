# x1 quadrature sample on rising A. P0 A, P1 B. Shift eight directions.
# B low means A leads. Host counts direction bits to derive net displacement.
count 8
next: seek 0 0 12
seek 0 1 12
in 1 msb
loop next
halt
