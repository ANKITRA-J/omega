# 93LC46 x16 READ, address 0x15. P3 CS, P1 CLK, P0 DI, P2 DO.
# Assume DO is valid 30 clocks after CLK rises. Dummy must be low.
pin 3 low
pin 1 low
pin 3 high @32
pin 0 high @30
call clock
imm 0x95
count 8
cmd: out 0 msb pp @30
call clock
loop cmd
if 2 1 bad
call octet
save 0
call octet
swap
readreg 0
pin 3 low @40
halt
clock: pin 1 high @40
pin 1 low @30
ret
octet: count 8
bit: pin 1 high @30
in 2 msb @10
pin 1 low @40
loop bit
ret
bad: pin 3 low
pin 6 high @40
halt
