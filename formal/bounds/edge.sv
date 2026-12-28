// SPDX-License-Identifier: Apache-2.0
// Sample request and veto before edge n, inspect registered pins after it.
module edge_proof(input clk);
    (* anyconst *) reg [335:0] rules;
    (* anyseq *) reg [3:0] req,drop,policy;
    (* anyseq *) reg [15:0] target;
    (* anyseq *) reg [7:0] action;
    reg live=0;
    wire [13:0] drive,oe;
    wire [3:0] veto;
    wire [15:0] causes;
    omega_guard dut(clk,!live,rules,req,drop,policy,target,action,drive,oe,veto,causes);
    always @(posedge clk) live<=1;

    genvar lane,p;
    generate for(lane=0;lane<4;lane=lane+1) begin: check
        wire [3:0] dest=target[lane*4+:4];
        wire [1:0] act=action[lane*2+:2];
        wire [13:0] owned,allowed;
        wire [3:0] cause=causes[lane*4+:4];
        for(p=0;p<14;p=p+1) begin: pin
            wire [1:0] mode=rules[24*p+2+:2];
            assign owned[p]=rules[24*p+:2]==lane;
            assign allowed[p]=owned[p] && dest==p &&
                              (mode==2 || (p<8 && mode==1 && act!=1));
        end
        always @(posedge clk) if(live) begin
            // Denied ownership, invalid selector, open-drain high and policy
            // are immediate. The post-edge property covers all six causes.
            if(policy[lane] || (req[lane] && !(|allowed))) assert(veto[lane]);
            assert(veto[lane]==(cause>=1 && cause<=6));
            if($past(live && veto[lane])) begin
                assert((oe & owned)==0);
                assert((drive & owned)==0);
            end
        end
    end endgenerate

    // A reachable enabled output before denial rules out a zero-edge bound.
    // Require a second owner to stay enabled through the same transition.
    genvar k;
    generate for(k=1;k<=6;k=k+1) begin: witness
        always @(posedge clk) if(live)
            cover($past(live && oe[0] && oe[1] && !drop[0] && causes[3:0]==k &&
                        rules[1:0]==0 && rules[25:24]==1) && !oe[0] && oe[1]);
    end endgenerate
endmodule
