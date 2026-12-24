# Classify a high pulse on P5. Report short on P6 or long on P7.
pin 6 0
pin 7 0
wait 5 1 4096
wait 5 0 4096
late 31 long
pin 6 1
halt
long: pin 7 1
halt
