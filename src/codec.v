// SPDX-License-Identifier: Apache-2.0
`default_nettype none
// Shift one decoded bit at a time. CRC polynomial is MSB-aligned.
// Commands 2/3 launch autonomous two-phase symbols. Every physical action,
// including the scheduled transition, is subject to the same pin guard.
module omega_codec(input wire clk,reset,kill,issue,bit_in,sample,
  input wire [2:0] command,input wire [3:0] pin,
  input wire [31:0] poly,seed,shape,input wire [2:0] limit,
  output reg [31:0] crc,output reg busy,output reg fault,
  output reg emit,output reg [3:0] dest,output reg [1:0] action,
  output reg decoded,stuffer);
  reg nrzi,prev,second;
  reg [2:0] ones;
  reg [7:0] left,tail;
  wire [7:0] t1=bit_in ? shape[23:16] : shape[7:0];
  wire [7:0] t2=bit_in ? shape[31:24] : shape[15:8];
  wire insert=limit!=0 && ones==limit;
  always @(posedge clk) begin
    emit<=0; fault<=0;
    if(reset || kill) begin
      busy<=0; left<=0; tail<=0; nrzi<=1; prev<=1; second<=0;
      ones<=0; if(reset) crc<=seed; decoded<=0; stuffer<=0; dest<=0; action<=2;
    end else if(busy) begin
      left<=left-1'b1;
      if(left==1) begin
        if(tail!=0) begin
          emit<=1; action<={1'b0,second}; left<=tail; tail<=0;
        end else busy<=0;
      end
    end else if(issue) begin
      dest<=pin;
      stuffer<=0;
      case(command)
        0: crc<={crc[30:0],1'b0} ^ ((crc[31]^bit_in)?poly:0);
        1: begin nrzi<=nrzi ^ !bit_in; emit<=1; action<={1'b0,nrzi ^ !bit_in}; end
        2,3: begin
          if(t1==0 || t2==0) fault<=1;
          else begin
            emit<=1; busy<=1; left<=t1; tail<=t2;
            action<={1'b0,(command==3 || !bit_in)};
            second<=command==2 && bit_in;
          end
        end
        4: begin
          stuffer<=insert; decoded<=sample;
          if(insert && sample) fault<=1;
          ones<=(!sample || insert) ? 0 : ones+1'b1;
        end
        5: begin
          stuffer<=insert; emit<=1; action<={1'b0,bit_in && !insert};
          ones<=(!bit_in || insert) ? 0 : ones+1'b1;
        end
        6: begin decoded<=sample==prev; prev<=sample; end
        7: begin crc<=seed; ones<=0; nrzi<=1; prev<=1; decoded<=0; end
      endcase
    end
  end
endmodule
