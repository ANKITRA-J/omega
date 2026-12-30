// SPDX-License-Identifier: Apache-2.0
`default_nettype none
// Arty A7-35T pure-passthrough wrapper (36 MHz) connecting real physical Pi
// wires directly into unmodified frozen Omega (554737d) for a sealed blind
// unknown-signal identification & playback experiment.
//
// Zero protocol, capture, decode, or timing logic exists in this wrapper.
//   JA1-4, JA7 -> Omega host SPI (48-bit)
//   JA8 (BCM 21, B18) -> Omega P4 (uio_in[4])  [GPIO blind stimulus wire]
//   A9  (FT2232H TX)  -> Omega P5 (uio_in[5])  [Hardware UART blind wire]
//   Omega P0 (uio_out[0], tri-stated unless driven) -> JC1 (U12, BCM 16 input)
module omega_arty_blind(
    input  wire       clk100,
    input  wire       arm,
    input  wire       cs_n,
    input  wire       sclk,
    input  wire       mosi,
    output wire       miso,
    input  wire       gpio_in,
    input  wire       uart_rx,
    output wire       pb_out,
    output wire [3:0] led
);
    wire clk, locked;
    arty_clock #(.MULT(9), .DIVIDE(25)) clocks(clk100, clk, locked);

    (* ASYNC_REG="TRUE" *) reg [1:0] arm_s = 0;
    reg [4:0] startup = 0;
    always @(posedge clk) begin
        arm_s <= {arm_s[0], locked && arm};
        if (!arm_s[1]) startup <= 0;
        else if (!(&startup)) startup <= startup + 1'b1;
    end
    wire live = locked && arm_s[1] && (&startup);

    wire [7:0] out, drive, oe;
    wire [7:0] pad_in = {2'b0, uart_rx, gpio_in, 4'b0};
    tt_um_ankitraj_interval core(
        {5'b0, mosi, sclk, cs_n}, out, pad_in,
        drive, oe, 1'b1, clk, &startup
    );

    assign pb_out = (live && oe[0]) ? drive[0] : 1'bz;
    assign miso   = (!live || cs_n) ? 1'bz : out[0];
    assign led    = {uart_rx, gpio_in, live, locked};
endmodule
