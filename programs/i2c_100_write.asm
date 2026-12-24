# 100 kHz nominal, single-controller write. r0 = (address << 1) | 0
# r1 = write byte. r2 = address NACK. r3 = data NACK.
pin 0 z
pin 1 z
wait 1 1 4096
wait 0 1 4096
delay @250
pin 0 0 @250
load 0
count 8
address:
pin 1 0 @20
out 0 msb od @230
pin 1 z
wait 1 1 4096
delay @245
loop address
pin 1 0 @20
pin 0 z @230
pin 1 z
wait 1 1 4096
in 0 msb @244
save 2
if 0 1 stop
load 1
count 8
data:
pin 1 0 @20
out 0 msb od @230
pin 1 z
wait 1 1 4096
delay @245
loop data
pin 1 0 @20
pin 0 z @230
pin 1 z
wait 1 1 4096
in 0 msb @244
save 3
if 0 1 stop
stop:
pin 1 0 @20
pin 0 0 @230
pin 1 z
wait 1 1 4096
delay @250
pin 0 z @250
halt
