# 400 kHz nominal, single-controller write. r0 = (address << 1) | 0
# r1 = write byte. r2 = address NACK. r3 = data NACK.
pin 0 z
pin 1 z
wait 1 1 4096
wait 0 1 4096
delay @70
pin 0 0 @55
load 0
count 8
address:
pin 1 0 @5
out 0 msb od @65
pin 1 z
wait 1 1 4096
delay @50
loop address
pin 1 0 @5
pin 0 z @65
pin 1 z
wait 1 1 4096
in 0 msb @49
save 2
if 0 1 stop
load 1
count 8
data:
pin 1 0 @5
out 0 msb od @65
pin 1 z
wait 1 1 4096
delay @50
loop data
pin 1 0 @5
pin 0 z @65
pin 1 z
wait 1 1 4096
in 0 msb @49
save 3
if 0 1 stop
stop:
pin 1 0 @5
pin 0 0 @65
pin 1 z
wait 1 1 4096
delay @55
pin 0 z @70
halt
