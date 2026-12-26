// SPDX-License-Identifier: Apache-2.0
`default_nettype none
// Each destination has its own rotating-priority arbiter and four words.
// Credits use registered occupancy. A full queue offers credit after a pop.
module omega_queue(input wire clk,reset,input wire [3:0] requests,
  input wire [127:0] words,input wire pop, output wire [3:0] grants,
  output wire valid,output wire [31:0] head,output reg [2:0] used);
  reg [31:0] mem [0:3];
  reg [1:0] first,rd,wr;
  reg [3:0] win;
  reg [1:0] who;
  integer k;
  always @* begin
    win=0;
    who=0;
    for(k=3;k>=0;k=k-1) begin
      if(requests[first + k[1:0]]) begin
        who=first + k[1:0];
        win=4'b0001<<who;
      end
    end
  end
  assign grants=used==4 ? 4'b0 : win;
  assign valid=used!=0;
  assign head=mem[rd];
  wire take=pop && valid;
  wire give=|grants;
  always @(posedge clk) begin
    if(reset) begin used<=0; first<=0; rd<=0; wr<=0; end
    else begin
      if(give) begin
        mem[wr]<=words[who*32+:32];
        wr<=wr+1'b1;
        first<=who+1'b1;
      end
      if(take) rd<=rd+1'b1;
      if(take!=give) used<=give ? used+1'b1 : used-1'b1;
    end
  end
endmodule

module omega_fabric(input wire clk,reset,input wire [3:0] push,pop,
  input wire [7:0] destinations,input wire [127:0] words,
  output wire [3:0] granted,valid,output wire [127:0] heads,output wire [11:0] fill);
  wire [15:0] g;
  genvar d,s;
  generate for(d=0;d<4;d=d+1) begin: dest
    wire [3:0] req;
    for(s=0;s<4;s=s+1) begin: source
      assign req[s]=push[s] && destinations[2*s+:2]==d;
    end
    omega_queue fifo(clk,reset,req,words,pop[d],g[d*4+:4],valid[d],heads[d*32+:32],fill[d*3+:3]);
    assign granted[d]=g[d]|g[4+d]|g[8+d]|g[12+d];
  end endgenerate
endmodule
