// SPDX-License-Identifier: Apache-2.0
// Check decode against explicit bit predicates, state hold and transitions.
module policy_proof(input clk);
    (* anyseq *) reg [511:0] rows;
    (* anyseq *) reg active, reset;
    (* anyseq *) reg [7:0] observed;
    wire [3:0] state, abort_mask;
    wire frozen;
    omega_policy dut(clk, reset, active, rows, observed, state, abort_mask, frozen);
    wire [31:0] selected = rows >> (state*32);
    wire [7:0] disagreements = selected[7:0] & (observed ^ selected[15:8]);
    wire enabled = active && selected[31];
    wire matched = !disagreements;
    reg valid=0;
    always @(posedge clk) begin
        valid<=1;
        assert(frozen == (enabled && matched && selected[28]));
        assert(abort_mask == ((enabled && matched) ? selected[27:24] : 0));
        if(valid) begin
            if($past(reset)) assert(state==0);
            else if(!$past(enabled)) assert(state==$past(state));
            else if($past(matched)) assert(state==$past(selected[19:16]));
            else assert(state==$past(selected[23:20]));
            cover($past(enabled && !matched && !reset) && state!=0 && frozen && abort_mask==8);
            cover($past(frozen && reset) && state==0 && !active && !frozen);
        end
    end
endmodule
