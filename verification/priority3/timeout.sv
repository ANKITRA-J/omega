// SPDX-License-Identifier: Apache-2.0
// Observe queue rank and WAIT timeout transitions in the unmodified engine.
// Instructions and I/O are symbolic. A blocked operation keeps its IR until
// it retires or faults. Pauses/codec stalls consume no queue credit.
module timeout_proof(input wire clk);
    (* anyseq *) reg reset,start,pause,step,available,accepted,stop,codec_busy,codec_fault;
    (* anyseq *) reg [15:0] instr,pins;
    (* anyseq *) reg [31:0] incoming;
    reg started=0;
    wire clear=!started || reset;
    wire running,push,pop,last_word;
    wire [1:0] prime;
    wire [3:0] fault;
    wire [7:0] pc;
    wire [11:0] delay_left,divider;
    wire [15:0] waited,ir,since_edge,dt;
    wire [23:0] age;
    wire [4:0] flags;
    omega_engine dut(
        .clk(clk),.reset(clear),.start(start),.pause(pause),.step(step),
        .program_write(1'b0),.program_addr(8'd0),.length(9'd256),
        .instr(instr),.pins(pins),.lower(16'd1),.upper(16'hffff),.slew(16'd0),.bias(8'd0),
        .stop(stop),.veto(4'd6),.accepted(accepted),.available(available),.incoming(incoming),
        .has_codec(1'b1),.codec_busy(codec_busy),.codec_emit(1'b0),.codec_fault(codec_fault),
        .decoded(1'b0),.stuffed(1'b0),.crc(32'd0),
        .running(running),.pc(pc),.fault(fault),.push(push),.pop(pop),.dt(dt),.flags(flags),
        .prime(prime),.last_word(last_word),.delay_left(delay_left),.waited(waited),
        .ir(ir),.age(age),.divider(divider),.since_edge(since_edge));

    wire active=running && !clear && !start && !stop && !codec_fault;
    wire slot=active && !last_word && prime==0 && delay_left==0;
    wire enabled=(!pause || step) && !codec_busy;
    wire get=ir==16'hb000;
    wire put=ir[15:12]==10 && ir[5:0]==0;
    wire queue=slot && (get || put);
    wire grant=get ? available : accepted;
    wire wait_op=slot && ir[15:12]==9 && ir[5:0]>=1 && ir[5:0]<=16;
    wire match=pins[ir[11:8]]==ir[7];
    wire [16:0] budget=17'd1<<ir[4:0];
    wire [16:0] attempts={1'b0,waited}+1;
    wire [16:0] remaining=17'd65536-{1'b0,waited};
    wire expired=wait_op && enabled && !match && divider==0 && attempts>=budget;
    reg saw_expiry=0, relaunched=0;
    always @(posedge clk) begin
        started<=1;
        if(expired) saw_expiry<=1;
        if(saw_expiry && start && !clear) relaunched<=1;
        if(queue) begin
            assert(push==(enabled && put));
            assert(pop==(enabled && get));
        end
        if(started) begin
            if($past(clear || start)) begin
                assert(!fault && pc==0 && waited==0 && age==0 && prime==2);
                assert(running==$past(start && !clear));
            end
            if($past(active && pause && !step)) begin
                assert(age==($past(age)==24'hffffff ? 24'hffffff : $past(age)+1));
                if(!$past(divider) && $past(since_edge)==65535) assert(since_edge==65535);
            end
            if($past(queue && !enabled)) begin
                assert(running && pc==$past(pc) && ir==$past(ir));
                assert(remaining==$past(remaining));
            end
            if($past(queue && enabled)) begin
                if($past(grant)) begin
                    assert(running && waited==0 && pc==$past(pc)+1'b1);
                end else if($past(remaining)==1) begin
                    assert(!running && fault==11 && pc==$past(pc));
                end else begin
                    assert(running && ir==$past(ir) && pc==$past(pc));
                    assert(remaining+1==$past(remaining));
                end
            end
            if($past(wait_op && enabled)) begin
                if($past(match)) begin
                    assert(running && waited==0 && pc==$past(pc)+1'b1);
                    if(!$past(ir[6])) begin
                        assert(flags[1]==($past(since_edge)==65535));
                        assert(dt==($past(since_edge)==65535 ? 65535 : $past(since_edge)+1));
                    end
                end else if($past(expired)) assert(!running && fault==9);
                else begin
                    assert(running && ir==$past(ir) && pc==$past(pc));
                    assert(waited==$past(waited)+($past(divider)==0));
                end
            end
            cover(queue && get && !grant && enabled && waited==1);
            cover(queue && put && grant && enabled && waited==2);
            cover(queue && pause && step && enabled);
            cover(relaunched && queue && enabled && grant);
        end
    end
endmodule
