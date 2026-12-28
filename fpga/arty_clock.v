// SPDX-License-Identifier: Apache-2.0
`default_nettype none
// E3 is the 100 MHz oscillator on the Arty A7. One clock domain
// clocks the SoC and all its peripherals. Default 1 GHz VCO and 25 MHz output.
module arty_clock #(parameter MULT=10, DIVIDE=40)(input wire clk100, output wire clk, output wire ready);
    wire feedback, raw, locked;
    PLLE2_BASE #(.CLKIN1_PERIOD(10.000),.DIVCLK_DIVIDE(1),
                 .CLKFBOUT_MULT(MULT),.CLKOUT0_DIVIDE(DIVIDE)) pll (
        .CLKIN1(clk100),.CLKFBOUT(feedback),.CLKFBIN(feedback),
        .CLKOUT0(raw),.CLKOUT1(),.CLKOUT2(),.CLKOUT3(),.CLKOUT4(),.CLKOUT5(),
        .RST(1'b0),.PWRDWN(1'b0),.LOCKED(locked));
    BUFG global_buffer(.I(raw),.O(clk));
    (* ASYNC_REG="TRUE" *) reg [3:0] stable=4'b0;
    always @(posedge clk or negedge locked)
        if (!locked) stable<=0;
        else stable<={stable[2:0],1'b1};
    assign ready=stable[3];
endmodule
