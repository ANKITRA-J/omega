// SPDX-License-Identifier: Apache-2.0
`default_nettype none
`include "isa.vh"
module tt_um_ankitraj_interval(
  input wire [7:0] ui_in,output wire [7:0] uo_out,
  input wire [7:0] uio_in,output wire [7:0] uio_out,uio_oe,
  input wire ena,clk,rst_n);
  (* async_reg="true" *) reg [15:0] meta,sync;
  wire reset=!ena || !rst_n;
  always @(posedge clk) begin
    if(reset) begin meta<=16'h0001; sync<=16'h0001; end
    else begin meta<={uio_in,ui_in}; sync<=meta; end
  end
  wire valid,bad,miso;
  wire [47:0] packet;
  wire [31:0] digest;
  reg [31:0] reply;
  wire [3:0] command=packet[47:44];
  wire [1:0] lane=packet[43:42];
  wire [9:0] index=packet[41:32];
  wire [31:0] data=packet[31:0];
  wire abort_cmd=valid && command==`OM_HOST_ABORT;
  wire clear=reset || abort_cmd || sync[3];
  omega_host host(clk,reset || sync[3],sync[0],sync[1],sync[2],reply,miso,valid,bad,packet,digest);
  reg sealed,started,load_error;
  reg [3:0] paused;
  reg [8:0] length [0:3];
  reg [335:0] rules;
  reg [511:0] policy;
  reg [31:0] bounds [0:3];
  reg [23:0] adjust [0:3];
  reg [31:0] poly [0:1],seed [0:1],shape [0:1];
  reg [5:0] assignment [0:1];
  reg [3:0] we;
  reg [15:0] wdata;
  wire [31:0] addr;
  wire [63:0] q;
  wire [3:0] running,push,pop,granted,available,normal_write,veto;
  wire [3:0] strobe,c_issue,c_serial,c_sample,c_has,c_busy,c_emit,c_fault,c_dec,c_stuff;
  wire [7:0] routes,nact,act;
  wire [11:0] fill,c_cmd,kind;
  wire [15:0] faults,normal_pin,pin,causes;
  wire [19:0] flags;
  wire [31:0] pcs,rx,tx;
  wire [63:0] dt,period,dt_min,dt_max,margin;
  wire [127:0] tokens,heads,c_crc;
  wire [13:0] drive,oe;
  wire [7:0] observed=(drive[7:0]&oe[7:0]) | (sync[15:8]&~oe[7:0]);
  wire [15:0] samples={drive[3:0],sync[7:4],sync[15:8]};
  wire [3:0] state,policy_abort;
  wire freeze;
  reg [8:0] trace_addr,wrptr;
  reg [31:0] trace_din;
  reg trace_wr,frozen,wrapped;
  wire [31:0] trace_dout;
  wire [3:0] empty={length[3]==0,length[2]==0,length[1]==0,length[0]==0};
  wire can_start=sealed && !started && !load_error && (|data[3:0]) && !(|(data[3:0]&empty));
  wire launch=valid && command==`OM_HOST_RUN && can_start && !clear;
  wire [3:0] start=launch?data[3:0]:0;
  wire loading=valid && !sealed && !load_error && !clear;
  wire code=loading && command==`OM_HOST_CODE && index<256 && index[8:0]==length[lane] && !(|data[31:16]);
  wire [3:0] writes=code ? (4'b1<<lane):0;
  wire [3:0] step=valid && command==`OM_HOST_DEBUG ? data[7:4] : 0;
  assign uio_oe=oe[7:0];
  assign uio_out=drive[7:0];
  assign uo_out={drive[13:8],(load_error || (|faults) || frozen),miso};
  integer i;
  reg [1:0] trace_read;
  always @(posedge clk) begin
    we<=writes;
    wdata<=data[15:0];
    trace_read<={trace_read[0],1'b0};
    if(trace_read[1]) reply<=trace_dout;
    if(clear) begin
      sealed<=0; started<=0; load_error<=0; paused<=0; we<=0;
      rules<=0; policy<=0; reply<=0; trace_read<=0;
      for(i=0;i<4;i=i+1) begin
        length[i]<=0; bounds[i]<=32'hffff0001; adjust[i]<=0;
      end
      for(i=0;i<2;i=i+1) begin
        assignment[i]<=0; poly[i]<=32'h04c11db7;
        seed[i]<=32'hffffffff; shape[i]<=32'h1b303318;
      end
    end else if(bad) load_error<=1;
    else if(valid) begin
      case(command)
        `OM_HOST_NOP: ;
        `OM_HOST_CODE: if(!code) load_error<=1; else length[lane]<=length[lane]+1'b1;
        `OM_HOST_CFG: begin
          if(!loading) load_error<=1;
          else if(index<14 && data[3:2]!=3 && !(index>=8 && data[3:2]==1))
            rules[24*index+:24]<=data[23:0];
          else if(index>=16 && index<32) policy[32*index[3:0]+:32]<=data;
          else if(index==32 && data[15:0]!=0 && data[31:16]>=data[15:0]) bounds[lane]<=data;
          else if(index==33) adjust[lane]<=data[23:0];
          else if(index>=40 && index<=43 && !lane[1]) begin
            case(index[1:0])
              0: assignment[lane[0]]<=data[5:0];
              1: poly[lane[0]]<=data;
              2: seed[lane[0]]<=data;
              3: shape[lane[0]]<=data;
            endcase
          end else load_error<=1;
        end
        `OM_HOST_SEAL: begin
          if(!loading || data!=digest || (assignment[0][2] && assignment[1][2] &&
               assignment[0][1:0]==assignment[1][1:0])) load_error<=1;
          else sealed<=1;
        end
        `OM_HOST_RUN: if(!can_start) load_error<=1; else started<=1;
        `OM_HOST_DEBUG: paused<=data[3:0];
        `OM_HOST_TRACE: if((frozen || !(|running)) && index<512 && !trace_wr)
              trace_read[0]<=1;
          else reply<=32'hffffffff;
        `OM_HOST_READ: case(index)
          0: reply<={faults,4'd0,paused,wrapped,frozen,load_error,sealed,running};
          1: reply<={pcs[lane*8+:8],flags[lane*5+:5],kind[lane*3+:3],tx[lane*8+:8],rx[lane*8+:8]};
          2: reply<={period[lane*16+:16],dt[lane*16+:16]};
          3: reply<={dt_max[lane*16+:16],dt_min[lane*16+:16]};
          4: reply<={state,fill,margin[lane*16+:16]};
          5: reply<={14'b0,length[lane],wrptr};
          6: reply<=digest;
          7: reply<=c_crc[lane*32+:32];
          8: reply<={4'b0,oe,drive};
          default: reply<=0;
        endcase
        default: load_error<=1;
      endcase
    end
  end
  omega_fabric network(clk,clear,push,pop,routes,tokens,granted,available,heads,fill);
  omega_guard firewall(clk,clear,rules,strobe,~running,policy_abort,pin,act,drive,oe,veto,causes);
  omega_policy monitor(clk,clear,|running,policy,observed,state,policy_abort,freeze);

  wire [1:0] busy,emit,cf,decoded,stuffed;
  wire [7:0] cpins;
  wire [3:0] ca;
  wire [63:0] checks;
  genvar j;
  generate for(j=0;j<2;j=j+1) begin : codecs
    wire [1:0] sel=assignment[j][1:0];
    omega_codec block_codec(clk,clear || start[sel],!running[sel] || veto[sel],
      c_issue[sel] && assignment[j][2],c_serial[sel],c_sample[sel],
      c_cmd[sel*3+:3],normal_pin[4*sel+:4],poly[j],seed[j],shape[j],assignment[j][5:3],
      checks[32*j+:32],busy[j],cf[j],emit[j],cpins[4*j+:4],ca[2*j+:2],decoded[j],stuffed[j]);
  end
  for(j=0;j<4;j=j+1) begin : engines
    wire a=assignment[0][2] && assignment[0][1:0]==j;
    wire b=assignment[1][2] && assignment[1][1:0]==j;
    assign c_has[j]=a || b;
    assign c_busy[j]=c_has[j] && busy[b];
    assign c_emit[j]=c_has[j] && emit[b];
    assign c_fault[j]=c_has[j] && cf[b];
    assign c_dec[j]=c_has[j] && decoded[b];
    assign c_stuff[j]=c_has[j] && stuffed[b];
    assign c_crc[32*j+:32]=c_has[j] ? checks[32*b+:32] : 0;
    assign strobe[j]=running[j] && (c_emit[j] || normal_write[j]);
    assign pin[4*j+:4]=c_emit[j] ? cpins[4*b+:4] : normal_pin[4*j+:4];
    assign act[2*j+:2]=c_emit[j] ? ca[2*b+:2] : nact[2*j+:2];
    omega_engine cpu(clk,clear,start[j],paused[j],step[j],writes[j],index[7:0],
      length[j],q[j*16+:16],samples,bounds[j][15:0],bounds[j][31:16],
      adjust[j][15:0],adjust[j][23:16],veto[j],causes[j*4+:4],granted[j],available[j],
      heads[j*32+:32],push[j],pop[j],routes[j*2+:2],tokens[j*32+:32],
      normal_write[j],normal_pin[j*4+:4],nact[j*2+:2],c_has[j],c_busy[j],c_emit[j],
      c_fault[j],c_dec[j],c_stuff[j],c_crc[32*j+:32],c_issue[j],c_cmd[3*j+:3],c_serial[j],
      c_sample[j],addr[j*8+:8],pcs[j*8+:8],running[j],faults[j*4+:4],dt[j*16+:16],
      period[j*16+:16],dt_min[j*16+:16],dt_max[j*16+:16],rx[j*8+:8],tx[j*8+:8],
      flags[j*5+:5],kind[j*3+:3],margin[j*16+:16]);
  end endgenerate
  reg [7:0] previous;
  reg [9:0] delta;
  reg [3:0] prior_running;
  wire [3:0] sent=push & granted;
  wire [3:0] stopped=prior_running & ~running;
  wire [3:0] focus=|veto ? veto : |stopped ? stopped : |sent ? sent : strobe;
  wire [1:0] who=focus[0]?0:focus[1]?1:focus[2]?2:3;
  wire [3:0] cause=|veto ? causes[4*who+:4] : |stopped ? faults[4*who+:4] :
                   |sent ? 4'he : freeze ? 4'hf : 0;
  wire event_now=(observed!=previous) || (|veto) || (|sent) || (|stopped) || freeze || (&delta);
  always @(posedge clk) begin
    prior_running<=running;
    previous<=observed;
    trace_wr<=0;
    if(clear || launch) begin
      wrptr<=0; trace_addr<=0; delta<=0; frozen<=0; wrapped<=0;
      prior_running<=0; trace_din<=0;
    end else if(!frozen && ((|running)||(|prior_running))) begin
      if(event_now) begin
        trace_addr<=wrptr; wrptr<=wrptr+1'b1; trace_wr<=1;
        if(&wrptr) wrapped<=1;
        trace_din<={cause,who,pcs[who*8+:8],delta,observed};
        delta<=0;
        if((|veto) || freeze || (|(stopped & {(|faults[15:12]),(|faults[11:8]),(|faults[7:4]),(|faults[3:0])}))) frozen<=1;
      end else delta<=delta+1'b1;
    end else if(valid && command==`OM_HOST_TRACE && !trace_wr) trace_addr<=index[8:0];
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
