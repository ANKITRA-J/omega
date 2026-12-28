# Mode 0, P3 CSn, P1 SCK, P0 MOSI, P2 MISO. One octet per CS.
# Reply 0xa5 then the previous received byte. External clock must pause
# long enough for synchronization and software setup before the first edge.
imm 0xa5
next: seek 3 0 16
count 8
bit: out 2 msb pp
seek 1 1 16
in 0 msb
seek 1 0 16
loop bit
pin 2 z
swap
seek 3 1 16
jmp next
