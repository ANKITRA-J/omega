// SPDX-License-Identifier: Apache-2.0
`default_nettype none
// Synchronized mode-0 host. A frame takes exactly 48 rising SCLK edges.
// Configuration writes update the rolling CRC only on a clean CS deassertion.
module omega_host(input wire clk,reset,cs_n,sck,mosi,
  input wire [31:0] reply, output wire miso, output reg valid, bad,
  output reg [47:0] packet, output reg [31:0] digest);
  reg old_cs,old_sck;
  reg [5:0] count;
  reg [31:0] crc;
  reg [47:0] tx;
  assign miso=tx[47];
  always @(posedge clk) begin
    valid<=0;
    bad<=0;
    old_cs<=cs_n;
    old_sck<=sck;
    if(reset) begin
      old_cs<=1;
      old_sck<=0;
      count<=0;
      digest<=32'hffffffff;
      tx<=0;
      packet<=0;
      crc<=0;
    end else if(!cs_n && old_cs) begin
      count<=0;
      tx<={16'h4f4d,reply};
      crc<=digest;
    end else if(cs_n && !old_cs) begin
      if(count!=48) bad<=1;
      else begin
        valid<=1;
        if(packet[47:44]==1 || packet[47:44]==2) digest<=crc;
        if(packet[47:44]==5) digest<=32'hffffffff;
      end
    end else if(!cs_n && sck && !old_sck) begin
      if(count<49) count<=count+1'b1;
      packet<={packet[46:0],mosi};
      crc<={crc[30:0],1'b0} ^ ((crc[31]^mosi)?32'h04c11db7:0);
    end else if(!cs_n && !sck && old_sck) tx<={tx[46:0],1'b0};
  end
endmodule
