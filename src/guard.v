// SPDX-License-Identifier: Apache-2.0
`default_nettype none
// Only this block drives any protocol output. Owner/class are static while
// engines run. A fault releases all outputs of that owner on the veto edge.
module omega_guard(input wire clk,reset,
  input wire [335:0] rules,
  input wire [3:0] request,release_lane,policy_abort,
  input wire [15:0] target,input wire [7:0] action,
  output reg [13:0] drive,oe,output wire [3:0] veto,
  output wire [15:0] causes);
  wire [13:0] overdue,short_active,short_idle;
  reg [11:0] low_ticks [0:13];
  reg [3:0] stable [0:13];
  genvar p,j;
  generate for(p=0;p<14;p=p+1) begin : pad
    wire [23:0] r=rules[24*p+:24];
    wire [1:0] owner=r[1:0], mode=r[3:2];
    wire [1:0] act=action[2*owner+:2];
    wire selected=request[owner] && target[4*owner+:4]==p;
    wire enable=!act[1];
    wire high=act==1;
    wire change=selected && ((enable!=oe[p]) || (enable && drive[p]!=high));
    // These predicates have no combinational dependence on any engine.
    assign overdue[p]=oe[p] && !drive[p] && r[15:4]!=0 && low_ticks[p]>=r[15:4];
    assign short_active[p]=oe[p] && stable[p]<r[19:16];
    assign short_idle[p]=!oe[p] && stable[p]<r[23:20];
    always @(posedge clk) begin
      if(reset || veto[owner] || release_lane[owner] || mode==0 || mode==3) begin
        drive[p]<=0; oe[p]<=0; low_ticks[p]<=0;
        if(reset) stable[p]<=15;
        else if(oe[p]) stable[p]<=1;
        else if(stable[p]!=15) stable[p]<=stable[p]+1'b1;
      end else begin
        if(selected) begin
          drive[p]<=high && mode==2;
          oe[p]<=enable && (!high || mode==2);
        end
        if(change) stable[p]<=1;
        else if(stable[p]!=15) stable[p]<=stable[p]+1'b1;
        if(selected ? (enable && !high) : (oe[p] && !drive[p])) begin
          if(low_ticks[p]!=4095) low_ticks[p]<=low_ticks[p]+1'b1;
        end else low_ticks[p]<=0;
      end
    end
  end
  for(j=0;j<4;j=j+1) begin : lane
    wire [3:0] dest=target[j*4+:4];
    wire [1:0] act=action[j*2+:2];
    // Apply each lane's request directly to its own checks. Selecting by
    // owner twice creates a path through every other lane's instruction.
    wire [13:0] permitted,od,expire,runt,turn;
    for(p=0;p<14;p=p+1) begin : check
      wire [3:0] claim=rules[24*p+:4];
      wire mine=claim[1:0]==j;
      wire selected=dest==p;
      wire writes=selected && request[j];
      assign od[p]=mine && selected && (p<8) && claim[3:2]==1;
      assign permitted[p]=od[p] || (mine && selected && claim[3:2]==2);
      assign expire[p]=mine && overdue[p] && !(writes && act!=0);
      assign runt[p]=writes && short_active[p] && (act[1] || drive[p]!=act[0]);
      assign turn[p]=writes && short_idle[p] && !act[1];
    end
    // A non-owner access always has priority over a duration violation.
    wire bad=request[j] && !(|permitted);
    wire high=request[j] && (|od) && act==1;
    wire [3:0] cause=policy_abort[j] ? 4'd6 : bad ? 4'd1 : high ? 4'd2 :
                    (|expire) ? 4'd3 : (|runt) ? 4'd4 : (|turn) ? 4'd5 : 4'd0;
    assign veto[j]=policy_abort[j] || bad || high || (|expire) || (|runt) || (|turn);
    assign causes[4*j+:4]=cause;
  end endgenerate
endmodule

// One state lookup per tick. Predicate sees registered post-guard outputs
// where driven, synchronized external levels elsewhere. Disabled rows hold.
module omega_policy(input wire clk,reset,active,input wire [511:0] table_bits,
  input wire [7:0] sense, output reg [3:0] state,output wire [3:0] abort_mask,
  output wire freeze);
  wire [31:0] row=table_bits[32*state+:32];
  wire pass=(sense & row[7:0])==(row[15:8] & row[7:0]);
  wire hit=active && row[31] && pass;
  assign abort_mask=hit ? row[27:24] : 0;
  assign freeze=hit && row[28];
  always @(posedge clk)
    if(reset) state<=0;
    else if(active && row[31]) state<=pass ? row[19:16] : row[23:20];
endmodule
