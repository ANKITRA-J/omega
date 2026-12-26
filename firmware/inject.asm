# The bench pulses P7 after SPI select. The forbidden high must be vetoed.
wait 7 1 16
pin 2 low @6
pin 2 high
halt
