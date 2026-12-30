// SPDX-License-Identifier: Apache-2.0
`default_nettype none
// Arty A7-35T wrapper (36 MHz) connecting unmodified frozen Omega (554737d)
// directly to the onboard 16 MB Quad-SPI Flash IC (single-SPI mode, read-only test).
//
// Zero SPI/flash logic exists in the wrapper. Pure pin passthrough:
//   Omega P0 (MOSI) -> qspi_dq[0]
//   Omega P1 (SCLK) -> STARTUPE2.USRCCLKO
//   Omega P2 (MISO) <- qspi_dq[1]
//   Omega P3 (CS#)  -> qspi_cs
//   qspi_dq[2] (WP#) and qspi_dq[3] (HOLD#) held high.
module omega_arty_qspi(
    input  wire       clk100,
    input  wire       arm,
    input  wire       cs_n,
    input  wire       sclk,
    input  wire       mosi,
    output wire       miso,
    output wire [3:0] led,
    output wire       qspi_cs,
    output wire       qspi_dq0,
    input  wire       qspi_dq1,
    output wire       qspi_dq2,
    output wire       qspi_dq3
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
    wire [7:0] pad_in = {5'b0, qspi_dq1, 2'b0};
    tt_um_ankitraj_interval core(
        {5'b0, mosi, sclk, cs_n}, out, pad_in,
        drive, oe, 1'b1, clk, &startup
    );

    // Hold flash deselected while unarmed/unconfigured; pass Omega pads verbatim when live.
    assign qspi_cs  = live ? (oe[3] ? drive[3] : 1'b1) : 1'b1;
    assign qspi_dq0 = live ? (oe[0] ? drive[0] : 1'b0) : 1'b0;
    wire   flash_clk = live ? (oe[1] ? drive[1] : 1'b0) : 1'b0;
    assign qspi_dq2 = 1'b1; // WP# inactive
    assign qspi_dq3 = 1'b1; // HOLD# inactive

    STARTUPE2 #(
        .PROG_USR("FALSE"),
        .SIM_CCLK_FREQ(0.0)
    ) startupe2_inst (
        .CFGCLK(), .CFGMCLK(), .EOS(), .PREQ(),
        .CLK(1'b0), .GSR(1'b0), .GTS(1'b0), .KEYCLEARB(1'b0),
        .PACK(1'b0), .USRCCLKO(flash_clk), .USRCCLKTS(1'b0),
        .USRDONEO(1'b1), .USRDONETS(1'b1)
    );

    assign miso = (!live || cs_n) ? 1'bz : out[0];
    assign led  = {out[1], !qspi_cs, live, locked};
endmodule
