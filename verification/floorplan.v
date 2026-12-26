// Trial top. Never a competition artifact.
`default_nettype none
module tt_um_ankitraj_interval(input wire [7:0] ui_in, uio_in, input wire clk,ena,rst_n,
output reg [7:0] uo_out, uio_out, uio_oe);
  wire [63:0] q;
  wire [31:0] trace_dout;
  reg [3:0] we;
  reg [31:0] addr,trace_din;
  reg [15:0] wdata;
  reg [8:0] trace_addr;
  reg trace_wr;
  always @(posedge clk) begin
    we <= ui_in[3:0];
    wdata <= {ui_in,uio_in};
    trace_addr <= {ena,ui_in};
    trace_wr <= ui_in[7];
    trace_din <= {q[15:0]^q[47:32],q[63:48]^q[31:16]};
    addr <= {addr[23:0],uio_in};
    uo_out <= rst_n ? trace_dout[31:24]^trace_dout[7:0] : 0;
    uio_out <= trace_dout[15:8];
    uio_oe <= trace_dout[23:16];
  end
  RM_IHPSG13_1P_256x16_c2_bm_bist imem0 (
    .A_CLK(clk), .A_MEN(1'b1), .A_WEN(we[0]), .A_REN(~we[0]),
    .A_ADDR(addr[0+:8]), .A_DIN(wdata), .A_DOUT(q[0+:16]),
    .A_DLY(1'b1), .A_BM({16{1'b1}}), .A_BIST_CLK(1'b0), .A_BIST_EN(1'b0),
    .A_BIST_MEN(1'b0), .A_BIST_WEN(1'b0), .A_BIST_REN(1'b0),
    .A_BIST_ADDR(8'b0), .A_BIST_DIN(16'b0), .A_BIST_BM(16'b0));
  RM_IHPSG13_1P_256x16_c2_bm_bist imem1 (
    .A_CLK(clk), .A_MEN(1'b1), .A_WEN(we[1]), .A_REN(~we[1]),
    .A_ADDR(addr[8+:8]), .A_DIN(wdata), .A_DOUT(q[16+:16]),
    .A_DLY(1'b1), .A_BM({16{1'b1}}), .A_BIST_CLK(1'b0), .A_BIST_EN(1'b0),
    .A_BIST_MEN(1'b0), .A_BIST_WEN(1'b0), .A_BIST_REN(1'b0),
    .A_BIST_ADDR(8'b0), .A_BIST_DIN(16'b0), .A_BIST_BM(16'b0));
  RM_IHPSG13_1P_256x16_c2_bm_bist imem2 (
    .A_CLK(clk), .A_MEN(1'b1), .A_WEN(we[2]), .A_REN(~we[2]),
    .A_ADDR(addr[16+:8]), .A_DIN(wdata), .A_DOUT(q[32+:16]),
    .A_DLY(1'b1), .A_BM({16{1'b1}}), .A_BIST_CLK(1'b0), .A_BIST_EN(1'b0),
    .A_BIST_MEN(1'b0), .A_BIST_WEN(1'b0), .A_BIST_REN(1'b0),
    .A_BIST_ADDR(8'b0), .A_BIST_DIN(16'b0), .A_BIST_BM(16'b0));
  RM_IHPSG13_1P_256x16_c2_bm_bist imem3 (
    .A_CLK(clk), .A_MEN(1'b1), .A_WEN(we[3]), .A_REN(~we[3]),
    .A_ADDR(addr[24+:8]), .A_DIN(wdata), .A_DOUT(q[48+:16]),
    .A_DLY(1'b1), .A_BM({16{1'b1}}), .A_BIST_CLK(1'b0), .A_BIST_EN(1'b0),
    .A_BIST_MEN(1'b0), .A_BIST_WEN(1'b0), .A_BIST_REN(1'b0),
    .A_BIST_ADDR(8'b0), .A_BIST_DIN(16'b0), .A_BIST_BM(16'b0));
  RM_IHPSG13_1P_512x32_c2_bm_bist trace_mem (
    .A_CLK(clk), .A_MEN(1'b1), .A_WEN(trace_wr), .A_REN(~trace_wr),
    .A_ADDR(trace_addr), .A_DIN(trace_din), .A_DOUT(trace_dout),
    .A_DLY(1'b1), .A_BM({32{1'b1}}), .A_BIST_CLK(1'b0), .A_BIST_EN(1'b0),
    .A_BIST_MEN(1'b0), .A_BIST_WEN(1'b0), .A_BIST_REN(1'b0),
    .A_BIST_ADDR(9'b0), .A_BIST_DIN(32'b0), .A_BIST_BM(32'b0));
endmodule
