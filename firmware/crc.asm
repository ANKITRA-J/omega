# CRC-32/MPEG-2 check value for ASCII digits 1 through 9.
codec reset 0
imm 49
call octet
imm 50
call octet
imm 51
call octet
imm 52
call octet
imm 53
call octet
imm 54
call octet
imm 55
call octet
imm 56
call octet
imm 57
call octet
pack
halt
octet: count 8
bit: codec crc 0
loop bit
ret
