// SPDX-License-Identifier: Apache-2.0
`default_nettype none
`include "isa.vh"
module omega_engine(input wire clk,reset,start,pause,step,program_write,input wire [7:0] program_addr,
  input wire [8:0] length,input wire [15:0] instr,input wire [15:0] pins,
  input wire [15:0] lower,upper,slew,input wire [7:0] bias,
  input wire stop,input wire [3:0] veto,
  input wire accepted,available,input wire [31:0] incoming,
  output wire push,pop,output wire [1:0] dest,output wire [31:0] token,
  output wire write_pin,output wire [3:0] pin,output wire [1:0] action,
  input wire has_codec,codec_busy,codec_emit,codec_fault,decoded,stuffed,
  input wire [31:0] crc,output wire codec_issue,output wire [2:0] codec_cmd,
  output wire serial, sample,
  output reg [7:0] fetch,pc,output reg running,output reg [3:0] fault,
  output reg [15:0] dt,period,dt_min,dt_max,output reg [7:0] rx,tx,
  output reg [4:0] flags,output reg [2:0] kind,output reg [15:0] margin);
  // The macro reads PC+2 while the registered word at PC issues.
  // A stall saves the next word just once. Taken branches refill both stages.
  reg [1:0] prime;
  reg hold,last_word,adjusting;
  reg signed [17:0] sum;
  reg [15:0] cached;
  reg [15:0] ir;
  wire [3:0] op=ir[15:12];
  wire [7:0] arg=ir[7:0];
  wire [11:0] imm=ir[11:0];
  reg [7:0] count;
  reg [11:0] delay_left;
  reg [7:0] regs [0:7];
  reg [7:0] returns [0:3];
  reg [2:0] sp;
  reg [23:0] age;
  reg [15:0] since_edge,waited;
  reg [3:0] scale;
  reg [11:0] divider;
  reg [7:0] threshold;
  wire sample_tick=divider==0;
  wire [11:0] reload=(12'd1<<scale)-1'b1;
  wire [15:0] limit=16'hffff>>(16-ir[4:0]);
  wire [15:0] ticks=imm==0 ? period : {4'b0,imm};
  wire [23:0] deadline={8'h00,ticks}-1'b1;
  wire [16:0] shifted={1'b0,dt}>>ir[2:0];
  wire signed [17:0] new_sum=$signed({1'b0,shifted})+$signed({{10{bias[7]}},bias});
  wire [15:0] clipped=sum<$signed({2'b0,lower}) ? lower :
                      sum>$signed({2'b0,upper}) ? upper : sum[15:0];
  wire up=clipped>period;
  wire [15:0] dist_p=up ? clipped-period : period-clipped;
  wire limited=slew!=0 && dist_p>slew;
  wire [15:0] adapted=limited ? (up ? period+slew : period-slew) : clipped;
  wire [15:0] dist_lo=dt-lower,dist_hi=upper-dt;
  wire [15:0] slack=(dt<lower || dt>upper) ? 0 : (dist_lo<dist_hi ? dist_lo:dist_hi);
  wire [7:0] bank=regs[ir[2:0]];
  assign pin=op==15 ? ir[3:0] : ir[11:8];
  assign sample=pins[op==15?ir[3:0]:pin];
  assign serial=op==15 ? tx[7] : (ir[6]?tx[7]:tx[0]);
  assign action=op==1 ? ir[7:6] : ((ir[7] && serial)?2'd3:{1'b0,serial});
  assign dest=ir[11:10];
  assign token={ir[9:7],flags,dt,ir[6]?tx:rx};
  assign codec_cmd=ir[10:8];
  wire invalid=last_word || {1'b0,pc}>=length;
  wire ready=running && prime==0 && !invalid && (!pause || step) && delay_left==0;
  reg illegal;
  always @* begin
    illegal=0;
    case(op)
      0: illegal=imm>11 || (imm==8 && sp==0);
      1,2: illegal=pin>=14;
      3: illegal=ir[7];
      4,7: illegal=pin!=0;
      5: illegal=pin!=0 || arg==0;
      6: illegal=pin!=0 || count==0;
      9: illegal=ir[5:0]==0 || ir[5:0]>16;
      10: illegal=|ir[5:0];
      11: illegal=|imm;
      13: illegal=ticks==0;
      14: case(pin)
        0: illegal=arg>=32;
        1: illegal=arg>6;
        2: illegal=arg>12;
        3: illegal=sp==4 || pc==255;
        4,5: illegal=0;
        default: illegal=1;
      endcase
      15: illegal=!has_codec || ir[11] || (|ir[7:4]);
      default: illegal=0;
    endcase
  end
  wire attempt=ready && !illegal && !codec_fault;
  wire matched=sample==ir[7];
  wire wait_block=op==9 && !matched;
  wire queue_block=(op==10 && !accepted) || (op==11 && !available);
  wire codec_block=codec_busy || (codec_emit && (op==1 || op==2));
  wire adjust_stall=op==14 && pin==1 && !adjusting;
  wire blocked=adjust_stall || wait_block || queue_block || (op==13 && age<deadline) || codec_block;
  // Narrow the early decode to just the checks for this opcode.
  wire issue_ok=ready && !codec_busy && !codec_fault;
  assign push=issue_ok && !stop && op==10 && ir[5:0]==0;
  assign pop=issue_ok && !stop && op==11 && imm==0;
  assign write_pin=issue_ok && !codec_emit && (op==1 || op==2) && ir[11:8]<14;
  assign codec_issue=attempt && !codec_block && !stop && op==15;
  wire time_out=wait_block && sample_tick && waited>=limit;
  wire missed=op==13 && age>deadline;
  wire queue_timeout=queue_block && waited==16'hffff;
  wire rejected=op==0 && imm==7 && (|flags[4:1]);
  wire internal_fault=illegal || time_out || missed || queue_timeout || rejected;
  wire [3:0] exception=stop ? veto : codec_fault ? 4'd12 :
      invalid ? 4'd7 : illegal ? 4'd8 : time_out ? 4'd9 :
      missed ? 4'd10 : queue_timeout ? 4'd11 :
      rejected ? 4'd13 : 4'd0;
  wire do_branch=op==7 || (op==6 && count>1) || (op==8 && matched) ||
                 (op==14 && (pin==3 || (pin==4 && dt>={8'd0,threshold}))) ||
                 (op==0 && imm==8);
  wire [7:0] branch_to=op==8 ? {1'b0,ir[6:0]} :
                 op==0 ? returns[sp[1:0]-1'b1] : arg;
  integer i;
  always @(posedge clk) begin
    if(reset || start) begin
      running<=start && !reset;
      fetch<=0; pc<=0; prime<=2; last_word<=0; hold<=0;
      dt<=0; rx<=0; tx<=0; count<=0; delay_left<=0; threshold<=0;
      age<=0; since_edge<=0; waited<=0; divider<=0; scale<=0; adjusting<=0; sum<=0;
      flags<=0; kind<=0; period<=lower; sp<=0; fault<=0;
      dt_min<=16'hffff; dt_max<=0; margin<=16'hffff;
      for(i=0;i<8;i=i+1) regs[i]<=0;
    end else if(program_write) fetch<=program_addr;
    else if(running) begin
      if(age!=24'hffffff) age<=age+1'b1;
      if(sample_tick) begin
        divider<=reload;
        if(since_edge!=16'hffff) since_edge<=since_edge+1'b1;
      end else divider<=divider-1'b1;
      if(stop || codec_fault || (ready && !codec_block && internal_fault) ||
         (prime==0 && invalid)) begin
        running<=0; fault<=exception;
      end else if(prime!=0) begin
        prime<=prime-1'b1; fetch<=fetch+1'b1;
        ir<=instr;
      end else if(!ready || blocked) begin
        if(ready && adjust_stall && !codec_block) begin
          sum<=new_sum; adjusting<=1;
        end
        if(!hold) cached<=instr;
        hold<=1;
        if(!pause || step) begin
          if(delay_left!=0) delay_left<=delay_left-1'b1;
          else if(!codec_block && ((wait_block && sample_tick) || queue_block)) waited<=waited+1'b1;
        end
      end else begin
        hold<=0; waited<=0; adjusting<=0;
        if(do_branch) begin
          pc<=branch_to; fetch<=branch_to; prime<=2;
        end else begin
          pc<=pc+1'b1; last_word<=pc==255; fetch<=fetch+1'b1;
          ir<=hold ? cached : instr;
        end
        case(op)
          `OM_OP_SYS: case(imm)
            `OM_SYS_HALT: begin running<=0; pc<=pc; end
            `OM_SYS_ANCHOR: age<=0;
            `OM_SYS_SWAP: begin rx<=tx; tx<=rx; end
            `OM_SYS_CLEAR: begin rx<=0; flags<=0; end
            `OM_SYS_MARK: begin since_edge<=0; divider<=reload; end
            `OM_SYS_PERIOD: dt<=period;
            `OM_SYS_RET: sp<=sp-1'b1;
            `OM_SYS_INVERT: tx<=~tx;
            `OM_SYS_UNPACK: begin rx<={rx[6:0],decoded}; flags[1]<=stuffed; end
            `OM_SYS_PACK: begin tx<=crc[31:24]; rx<=crc[7:0]; end
            default: ;
          endcase
          `OM_OP_PIN: delay_left<={6'b0,ir[5:0]};
          `OM_OP_OUT: begin
            delay_left<={6'b0,ir[5:0]};
            tx<=ir[6] ? {tx[6:0],1'b0} : {1'b0,tx[7:1]};
          end
          `OM_OP_IN: begin
            delay_left<={6'b0,ir[5:0]};
            rx<=ir[6] ? {rx[6:0],sample} : {sample,rx[7:1]};
          end
          `OM_OP_IMM: tx<=arg;
          `OM_OP_COUNT: count<=arg;
          `OM_OP_LOOP: count<=count-1'b1;
          `OM_OP_WAIT: if(!ir[6]) begin
            dt<=since_edge==16'hffff ? since_edge : since_edge+1'b1;
            since_edge<=0; divider<=reload; flags<={3'b0,since_edge==16'hffff,sample};
          end
          `OM_OP_GET: begin
            {kind,flags,dt,rx}<=incoming;
            tx<=incoming[7:0];
          end
          `OM_OP_DELAY: delay_left<=imm;
          `OM_OP_TICK: age<=0;
          `OM_OP_REG: case(pin)
            0: case(ir[4:3])
              0: regs[ir[2:0]]<=tx;
              1: tx<=bank;
              2: regs[ir[2:0]]<=rx;
              3: rx<=bank;
            endcase
            1: begin
              period<=adapted;
              flags[4]<=limited || (sum!=$signed({2'b0,clipped}));
              if(dt<dt_min) dt_min<=dt;
              if(dt>dt_max) dt_max<=dt;
              if(slack<margin) margin<=slack;
            end
            2: begin scale<=ir[3:0]; divider<=0; since_edge<=0; end
            3: begin returns[sp[1:0]]<=pc+1'b1; sp<=sp+1'b1; end
            5: threshold<=arg;
            default: ;
          endcase
          `OM_OP_CODEC: if(codec_cmd<=3 || codec_cmd==5)
              tx<={tx[6:0],1'b0};
          default: ;
        endcase
      end
    end
  end
endmodule
