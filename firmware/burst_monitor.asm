# Independent CRC of the actual SPI pad samples. No access to the byte queue.
scale 3
seek 3 1 16
call octet
call octet
call octet
call octet
call octet
call octet
call octet
call octet
halt
octet: seek 3 0 16
count 8
edge: seek 1 1 16
in 0 msb
seek 1 0 16
loop edge
swap
count 8
bit: codec crc 0
loop bit
ret
