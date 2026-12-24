# UART 8N1, 115200 baud at 50 MHz. r0 is the payload.
pin 0 1 @434
load 0
count 8
pin 0 0 @434
bit:
out 0 lsb pp @433
loop bit
pin 0 1 @434
halt
