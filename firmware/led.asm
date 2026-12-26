# GRB at 60 MHz. Set shape to 0x23263514. See below.
# t0 high 20, low phase 53. t1 high 38, low phase 35.
# One issue and one spacer per symbol give a 75-cycle cell.
imm 0x96
codec pwm 0
nop
codec pwm 0
nop
codec pwm 0
nop
codec pwm 0
nop
codec pwm 0
nop
codec pwm 0
nop
codec pwm 0
nop
codec pwm 0
imm 0xe1
codec pwm 0
nop
codec pwm 0
nop
codec pwm 0
nop
codec pwm 0
nop
codec pwm 0
nop
codec pwm 0
nop
codec pwm 0
nop
codec pwm 0
imm 0x5
codec pwm 0
nop
codec pwm 0
nop
codec pwm 0
nop
codec pwm 0
nop
codec pwm 0
nop
codec pwm 0
nop
codec pwm 0
nop
codec pwm 0
count 5
reset: delay 4000
loop reset
halt
