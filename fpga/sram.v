// SPDX-License-Identifier: Apache-2.0
// Port declarations adapted from the Tiny Tapeout SRAM example.
// FPGA substitute for the exact full-word, BIST-disabled connections in project.v.
// This file is used in FPGA builds only. Never include it in the ASIC flow.
`default_nettype none
module RM_IHPSG13_1P_256x16_c2_bm_bist (
    input  wire        A_CLK,
    input  wire        A_MEN,
    input  wire        A_WEN,
    input  wire        A_REN,
    input  wire [7:0]  A_ADDR,
    input  wire [15:0] A_DIN,
    input  wire        A_DLY,
    output reg [15:0] A_DOUT,
    input  wire [15:0] A_BM,
    input  wire        A_BIST_CLK,
    input  wire        A_BIST_EN,
    input  wire        A_BIST_MEN,
    input  wire        A_BIST_WEN,
    input  wire        A_BIST_REN,
    input  wire [7:0]  A_BIST_ADDR,
    input  wire [15:0] A_BIST_DIN,
    input  wire [15:0] A_BIST_BM
);
    (* ram_style = "block" *) reg [15:0] memory [0:255];
    always @(posedge A_CLK) begin
        if (A_MEN && A_WEN) memory[A_ADDR] <= A_DIN;
        if (A_MEN && A_REN) A_DOUT <= memory[A_ADDR];
    end
endmodule
module RM_IHPSG13_1P_512x32_c2_bm_bist (
    input  wire        A_CLK,
    input  wire        A_MEN,
    input  wire        A_WEN,
    input  wire        A_REN,
    input  wire [8:0]  A_ADDR,
    input  wire [31:0] A_DIN,
    input  wire        A_DLY,
    output reg [31:0] A_DOUT,
    input  wire [31:0] A_BM,
    input  wire        A_BIST_CLK,
    input  wire        A_BIST_EN,
    input  wire        A_BIST_MEN,
    input  wire        A_BIST_WEN,
    input  wire        A_BIST_REN,
    input  wire [8:0]  A_BIST_ADDR,
    input  wire [31:0] A_BIST_DIN,
    input  wire [31:0] A_BIST_BM
);
    (* ram_style = "block" *) reg [31:0] memory [0:511];
    always @(posedge A_CLK) begin
        if (A_MEN && A_WEN) memory[A_ADDR] <= A_DIN;
        if (A_MEN && A_REN) A_DOUT <= memory[A_ADDR];
    end
endmodule
