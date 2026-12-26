# CRC over the bytes accepted by the UART receiver.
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
count 8
bit: codec crc 0
loop bit
ret
