module guard_proof(input clk);
    (* anyconst *) reg [335:0] rules;
    (* anyseq *) reg [3:0] req,drop,abort_lane;
    (* anyseq *) reg [15:0] target;
    (* anyseq *) reg [7:0] act;
    wire [13:0] drive,oe;
    wire [3:0] veto;
    wire [15:0] cause;
    reg started=0;
    omega_guard dut(clk,!started,rules,req,drop,abort_lane,target,act,drive,oe,veto,cause);
    (* anyconst *) reg [3:0] p;
    wire [23:0] rule=rules[p*24+:24];
    wire [1:0] owner=rule[1:0];
    wire [1:0] mode=rule[3:2];
    wire write=req[owner] && target[owner*4+:4]==p;
    wire [1:0] a=act[owner*2+:2];
    wire release_now=drop[owner] || veto[owner];
    always @(posedge clk) begin
        assume(p<14);
        started<=1;
        if(started) begin
            if(mode==1) assert(!drive[p]);
            if(mode==0 || mode==3) assert(!oe[p] && !drive[p]);
            if(!$past(started) || $past(release_now)) assert(!oe[p] && !drive[p]);
            if($past(started && !release_now && !write)) begin
                assert(oe[p]==$past(oe[p]));
                assert(drive[p]==$past(drive[p]));
            end
            if($past(started && write && !release_now && mode==2 && a==1))
                assert(oe[p] && drive[p]);
            cover(oe[p] && drive[p] && mode==2);
            cover(oe[p] && !drive[p] && mode==1 && veto[owner]);
        end
        // The fast inhibit and the prioritized diagnostic must agree.
        assert(veto[0]==(|cause[3:0]));
        assert(veto[1]==(|cause[7:4]));
        assert(veto[2]==(|cause[11:8]));
        assert(veto[3]==(|cause[15:12]));
        if(abort_lane[owner]) assert(veto[owner]);
        if(write && a==1 && mode==1) assert(veto[owner]);
        if(req[0] && target[3:0]==p && owner!=0) assert(veto[0]);
        if(req[1] && target[7:4]==p && owner!=1) assert(veto[1]);
        if(req[2] && target[11:8]==p && owner!=2) assert(veto[2]);
        if(req[3] && target[15:12]==p && owner!=3) assert(veto[3]);
    end
endmodule
