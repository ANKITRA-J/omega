# Exactly one stop bit between two 8N1 frames.
pin 0 1 @434
load 0
count 8
pin 0 0 @434
first: out 0 lsb pp @433
loop first
pin 0 1 @432
load 1
count 8
pin 0 0 @434
second: out 0 lsb pp @433
loop second
pin 0 1 @434
halt
