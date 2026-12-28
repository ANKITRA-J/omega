# Single TAP with IDCODE selected after reset. TMS P0, TCK P1,
# TDO P2, TDI P3. Bytes in E1,E2,E3,E0 (little endian).
pin 1 low
pin 3 low
pin 0 high
count 5
reset: call pulse
loop reset
pin 0 low
call pulse
pin 0 high
call pulse
pin 0 low
call pulse
call pulse
call byte
put 1 data rx
call byte
put 2 data rx
call byte
put 3 data rx
count 7
tail: call shift
loop tail
pin 0 high
call shift
call pulse
pin 0 low
call pulse
halt
byte: count 8
next: call shift
loop next
ret
shift: delay 8
pin 1 high @4
in 2 lsb @4
pin 1 low @8
ret
pulse: delay 8
pin 1 high @8
pin 1 low @8
ret
