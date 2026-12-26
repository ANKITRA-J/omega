# P0, reset and presence window only. R0 is observed presence level.
pin 0 low
count 8
low: delay 3600
loop low
pin 0 z
delay 4000
delay 200
in 0 lsb
save 0
count 7
end: delay 3600
loop end
halt
