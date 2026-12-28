`timescale 1ns/1ps
module PLLE2_BASE #(parameter CLKIN1_PERIOD=10.0, DIVCLK_DIVIDE=1, CLKFBOUT_MULT=9, CLKOUT0_DIVIDE=25) (
    input wire CLKIN1, CLKFBIN, RST, PWRDWN,
    output wire CLKFBOUT, CLKOUT0, CLKOUT1, CLKOUT2, CLKOUT3, CLKOUT4, CLKOUT5, LOCKED);
    reg out = 0, lock = 0;
    assign CLKFBOUT = CLKIN1;
    assign CLKOUT0 = out;
    assign CLKOUT1 = 0; assign CLKOUT2 = 0; assign CLKOUT3 = 0;
    assign CLKOUT4 = 0; assign CLKOUT5 = 0;
    assign LOCKED = lock;
    initial begin #100; lock = 1; end
    always #(13.888) out = ~out;
endmodule
module BUFG(input wire I, output wire O); assign O = I; endmodule
