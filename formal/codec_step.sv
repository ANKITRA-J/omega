// SPDX-License-Identifier: Apache-2.0
// Arbitrary commands, including cancellation during an active pulse.
// Check CRC recurrence for all polynomials and the two-phase launch contract.
module codec_step_proof(input clk);
    (* anyseq *) reg reset,kill,issue,serial,sample;
    (* anyseq *) reg [2:0] command,limit;
    (* anyseq *) reg [3:0] pin;
    (* anyseq *) reg [31:0] poly,seed,shape;
    wire [31:0] crc;
    wire busy,fault,emit,decoded,stuffer;
    wire [3:0] dest;
    wire [1:0] action;
    omega_codec dut(clk,reset,kill,issue,serial,sample,command,pin,poly,seed,shape,
                    limit,crc,busy,fault,emit,dest,action,decoded,stuffer);
    wire accept = !reset && !kill && !busy && issue;
    wire [15:0] phases = serial ? shape[31:16] : shape[15:0];
    wire empty = phases[15:8]==0 || phases[7:0]==0;
    wire [31:0] expected = (crc << 1) ^ ({32{crc[31]!=serial}} & poly);
    reg valid=0;
    always @(posedge clk) begin
        valid<=1;
        if(valid) begin
            if($past(reset || (accept && command==7))) assert(crc==$past(seed));
            else if($past(accept && command==0)) assert(crc==$past(expected));
            else assert(crc==$past(crc));
            if($past(reset || kill)) assert(!busy && !emit && !fault);
            if($past(accept && (command==2 || command==3))) begin
                if($past(empty)) assert(fault && !emit && !busy);
                else begin
                    assert(!fault && emit && busy && dest==$past(pin));
                    assert(action==($past(command==3 || !serial) ? 1 : 0));
                end
            end
            cover($past(accept && command==0) && crc!=$past(crc));
            cover($past(busy && kill) && !busy && !emit);
            cover($past(accept && command==3) && fault);
        end
    end
endmodule
