// SPDX-License-Identifier: Apache-2.0
// Yosys exposes these internal counters only for the inductive invariants.
module observed_guard(input clk,reset,input [335:0] rules,
    input [3:0] req,drop,abort_mask,input [15:0] target,input [7:0] act,
    output [13:0] drive,oe,output [3:0] veto,output [15:0] causes,
    output [167:0] lows,output [55:0] ages);
    wire [11:0] low [0:13];
    wire [3:0] age [0:13];
    genvar p;
    generate for(p=0;p<14;p=p+1) begin
        assign lows[p*12+:12]=low[p];
        assign ages[p*4+:4]=age[p];
    end endgenerate
    omega_guard actual(.clk(clk),.reset(reset),.rules(rules),.request(req),
        .release_lane(drop),.policy_abort(abort_mask),.target(target),.action(act),
        .drive(drive),.oe(oe),.veto(veto),.causes(causes),
        .\low_ticks[0] (low[0]), .\stable[0] (age[0]),
        .\low_ticks[1] (low[1]), .\stable[1] (age[1]),
        .\low_ticks[2] (low[2]), .\stable[2] (age[2]),
        .\low_ticks[3] (low[3]), .\stable[3] (age[3]),
        .\low_ticks[4] (low[4]), .\stable[4] (age[4]),
        .\low_ticks[5] (low[5]), .\stable[5] (age[5]),
        .\low_ticks[6] (low[6]), .\stable[6] (age[6]),
        .\low_ticks[7] (low[7]), .\stable[7] (age[7]),
        .\low_ticks[8] (low[8]), .\stable[8] (age[8]),
        .\low_ticks[9] (low[9]), .\stable[9] (age[9]),
        .\low_ticks[10] (low[10]), .\stable[10] (age[10]),
        .\low_ticks[11] (low[11]), .\stable[11] (age[11]),
        .\low_ticks[12] (low[12]), .\stable[12] (age[12]),
        .\low_ticks[13] (low[13]), .\stable[13] (age[13]));
endmodule

module temporal_proof(input clk);
    (* anyconst *) reg [335:0] rules;
    (* anyseq *) reg [3:0] req,drop,abort_mask;
    (* anyseq *) reg [15:0] target;
    (* anyseq *) reg [7:0] act;
    wire [13:0] drive,oe;
    wire [3:0] veto;
    wire [15:0] causes;
    wire [167:0] lows;
    wire [55:0] ages;
    reg started=0;
    observed_guard dut(clk,!started,rules,req,drop,abort_mask,target,act,
                       drive,oe,veto,causes,lows,ages);
    (* anyconst *) reg [3:0] pin;
    wire [23:0] rule=rules[pin*24+:24];
    wire [1:0] owner=rule[1:0];
    wire released=drop[owner] || veto[owner];
    wire [11:0] limit=rule[15:4];
    wire [11:0] duration=lows[pin*12+:12];
    wire [3:0] age=ages[pin*4+:4];
    wire is_low=oe[pin] && !drive[pin];
    wire [1:0] state={oe[pin],drive[pin]};
    // Check durations using only visible transitions. Saturation matters at
    // both the 4095-clock limit and the 15-clock minimum/turnaround.
    always @(posedge clk) begin
        assume(pin<14);
        started<=1;
        if(started) begin
            assert(oe[pin] || !drive[pin]);
            assert(is_low==(duration!=0));
            assert(limit==0 || duration<=limit);
            if(!$past(started)) begin
                assert(state==0 && duration==0 && age==15);
            end else begin
                if(is_low) assert(duration==($past(duration)==4095 ? 4095 : $past(duration)+1));
                if(state==$past(state)) assert(age==($past(age)==15 ? 15 : $past(age)+1));
                else begin
                    assert(age==1);
                    if($past(oe[pin]) && !$past(released)) assert($past(age)>=rule[19:16]);
                    if(!$past(oe[pin])) assert($past(age)>=rule[23:20]);
                end
                // Unconditional release always overrides a minimum pulse.
                if($past(released)) assert(state==0);
            end
            cover(duration==3 && limit==3 && veto[owner]);
            cover(age==2 && !oe[pin] && rule[23:20]==3 && causes[4*owner+:4]==5);
        end
    end
endmodule

module isolation_proof(input clk);
    // Two arbitrary executions share only the fixed rules and a single
    // lane's inputs. Other lanes can request any pin or be aborted at will.
    (* anyconst *) reg [335:0] rules;
    (* anyconst *) reg [1:0] lane;
    (* anyseq *) reg [3:0] req_a,req_b,drop_a,drop_b,abort_a,abort_b;
    (* anyseq *) reg [15:0] target_a,target_b;
    (* anyseq *) reg [7:0] act_a,act_b;
    wire [13:0] da,db,ea,eb;
    wire [3:0] va,vb;
    wire [15:0] ca,cb;
    wire [167:0] la,lb;
    wire [55:0] aa,ab;
    reg started=0;
    observed_guard a(clk,!started,rules,req_a,drop_a,abort_a,target_a,act_a,da,ea,va,ca,la,aa);
    observed_guard b(clk,!started,rules,req_b,drop_b,abort_b,target_b,act_b,db,eb,vb,cb,lb,ab);
    always @(posedge clk) begin
        started<=1;
        assume(req_a[lane]==req_b[lane] && drop_a[lane]==drop_b[lane]);
        assume(abort_a[lane]==abort_b[lane]);
        assume(target_a[lane*4+:4]==target_b[lane*4+:4]);
        assume(act_a[lane*2+:2]==act_b[lane*2+:2]);
        if(started) begin
            assert(va[lane]==vb[lane]);
            assert(ca[lane*4+:4]==cb[lane*4+:4]);
            cover(va!=vb && ea!=eb && ea[0] && lane==rules[1:0]);
        end
    end
    genvar p;
    generate for(p=0;p<14;p=p+1) begin
        always @(posedge clk) if(started && rules[24*p+:2]==lane) begin
            assert({da[p],ea[p]}=={db[p],eb[p]});
            assert(la[p*12+:12]==lb[p*12+:12]);
            assert(aa[p*4+:4]==ab[p*4+:4]);
        end
    end endgenerate
endmodule
