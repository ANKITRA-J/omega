// SPDX-License-Identifier: Apache-2.0
// Port-only checks, including the registered SRAM address during programming.
// The SRAM is synchronous. No force, state peeks or counter shortcuts.
`timescale 1ns/1ps
`default_nettype none
module engine_tb;
    reg clk=0, reset=0, start=0, pause=0, step=0, program_write=0;
    reg [7:0] program_addr=0, bias=0;
    reg [8:0] length=256;
    reg [15:0] instr, pins=0, lower=1, upper=65535, slew=0;
    reg stop=0, accepted=1, available=1;
    reg [3:0] veto=0;
    reg [31:0] incoming=0, crc=0;
    reg has_codec=1, codec_busy=0, codec_emit=0, codec_fault=0, decoded=0, stuffed=0;
    wire running, push, pop, write_pin, codec_issue, serial, sample;
    wire [3:0] pin, fault;
    wire [1:0] action, dest;
    wire [31:0] token;
    wire [2:0] codec_cmd, kind;
    wire [7:0] pc, fetch, rx, tx;
    wire [4:0] flags;
    wire [15:0] dt, period, dt_min, dt_max, margin;
    omega_engine dut(.*);

    reg [15:0] code [0:255];
    always @(posedge clk) instr <= code[fetch];
    integer clocks=0, i, power;
    task automatic cycle;
        begin #1; clk=1; #1; clk=0; #1; clocks=clocks+1; end
    endtask
    task automatic verify(input logic ok, input string label);
        if (ok !== 1'b1) begin
            $display("MISMATCH %s %0d",label,clocks);
            $finish;
        end
    endtask
    task automatic init;
        begin
            for(i=0;i<256;i=i+1) code[i]=0;
            reset=1; pause=0; step=0; accepted=1; available=1; pins=0;
            stop=0; veto=0; codec_busy=0; codec_emit=0; codec_fault=0;
            lower=1; bias=0; incoming=0; cycle(); reset=0;
            verify(!running && !fault && !push && !pop && !write_pin,"reset");
        end
    endtask
    task automatic boot;
        begin
            start=1; cycle(); start=0;
            verify(running && pc==0 && fetch==0 && period==lower,"launch");
            repeat(2) cycle();
        end
    endtask
    task automatic ended(input [3:0] cause, input string label);
        verify(!running && fault==cause && !push && !pop && !write_pin,label);
    endtask
    task automatic edge_test(input integer gap);
        begin
            init();
            // Sample P0 three times MSB first. The transition moves across sample 2.
            code[0]=16'h3042; code[1]=16'h3042; code[2]=16'h3040;
            boot(); repeat(gap) cycle(); pins=1; repeat(7-gap) cycle();
            verify(rx==(gap<=3 ? 3 : 1) && pc==3,"sample-edge");
            cycle(); ended(0,"sample-halt");
        end
    endtask
    initial begin
        if ($value$plusargs("age_power=%d",power)) begin
            // Age advances in debug pause. At 2^power the deadline has long passed.
            // Clearing this increment bit would wrap to zero and silently issue TICK 1.
            init(); code[0]=16'hd001; boot(); pause=1;
            repeat((1<<power)-2) cycle();
            pause=0; cycle(); ended(10,"paused-deadline");
            $display("MATCH %0d",clocks); $finish;
        end

        init(); program_write=1; program_addr=0; cycle();
        verify(fetch==0,"load-zero");
        program_addr=255; cycle(); verify(fetch==255,"load-full");
        program_write=0; lower=65535;
        code[0]=16'hd003; code[1]=16'hd001; // Two absolute deadlines without ANCHOR
        boot(); cycle(); verify(pc==1 && !fault,"first-deadline");
        cycle(); verify(pc==2 && !fault,"second-deadline");

        init(); code[0]=16'h9084; pins=1; boot(); cycle();
        verify(dt==3 && flags==1,"initial-elapsed");
        init(); code[0]=16'he402; boot(); cycle();
        verify(pc==2,"default-threshold");
        init(); code[0]=16'he100; bias=37; boot(); cycle();
        verify(pc==0,"adjust-first"); cycle();
        verify(period==37 && pc==1,"adjust-result");
        init(); code[0]=16'hb000; code[1]=16'he100; bias=1;
        incoming=32'h00ffff00; boot(); repeat(3) cycle();
        verify(period==65535 && flags[4],"wide-sum");
        init(); code[0]=16'hb000; code[1]=16'he100;
        incoming=32'h00600100; boot(); repeat(3) cycle();
        verify(margin==16'h6000,"margin-distance");

        init(); code[0]=11; code[1]=10; code[2]=11; code[3]=10;
        boot(); crc=32'hffffffff; cycle();
        verify(rx==255 && tx==255,"pack-ones");
        decoded=1; stuffed=1; cycle(); verify(rx==255 && flags[1],"unpack-ones");
        crc=0; cycle(); verify(rx==0 && tx==0,"pack-zeros");
        decoded=0; stuffed=0; cycle(); verify(rx==0 && !flags[1],"unpack-zeros");

        init(); code[0]=16'h4020; code[1]=16'h70ff; code[255]=0;
        boot(); cycle(); verify(tx==32,"first-immediate");
        cycle(); verify(pc==255 && fetch==255,"branch-high");
        repeat(3) cycle(); ended(0,"halt-255"); verify(pc==255,"halt-pc");
        init(); code[0]=16'h70fe; code[254]=16'h40c3; code[255]=1;
        boot(); repeat(5) cycle();
        verify(pc==0 && tx==195 && running,"refill-high");
        cycle(); ended(7,"past-last-word");
        init(); for(i=0;i<128;i=i+1) code[i]=1;
        code[128]=16'h40a5; boot(); repeat(129) cycle();
        verify(tx==165 && pc==129,"cross-127");

        init(); code[0]=16'he302; code[1]=8; code[2]=8;
        boot(); repeat(7) cycle(); ended(8,"return-empty");
        init(); // Nested calls at 0, 2, 4 and 6, unwinding through 8, 7, 5 and 3.
        for(i=0;i<8;i=i+2) begin code[i]=16'he300+i+2; code[i+1]=8; end
        code[1]=0; code[8]=8; boot(); repeat(24) cycle();
        verify(running && pc==1,"return-four"); cycle(); ended(0,"stack-halt");
        code[8]=16'he309; boot(); repeat(13) cycle(); ended(8,"stack-overflow");
        init(); code[0]=16'h50ff; code[1]=16'h6001; boot();
        repeat(764) cycle(); verify(running && pc==2 && !fault,"loop-255");

        edge_test(2); edge_test(3); edge_test(4);
        init(); code[0]=16'h103f; code[1]=16'h203f; code[2]=16'h303f;
        boot(); repeat(192) cycle(); verify(running && pc==3,"io-delay-64");
        cycle(); ended(0,"io-delay-halt");
        init(); code[0]=16'hcfff; boot(); repeat(4096) cycle();
        verify(pc==1 && running,"delay-4096"); cycle(); ended(0,"delay-halt");

        init(); code[0]=16'he20c; code[1]=16'hcffe; code[2]=16'h9084;
        code[3]=5; code[4]=16'hcffe; code[5]=16'h9084;
        code[6]=16'hcffe; code[7]=16'h9084; pins=1; boot();
        repeat(4097) cycle(); verify(dt==2 && pc==3,"scale-4096");
        repeat(4097) cycle(); verify(dt==1 && pc==6,"mark-4096");
        repeat(4096) cycle(); verify(dt==1 && pc==8,"wait-4096");
        init(); code[0]=16'h9081; pins=0; boot(); cycle();
        pins=1; cycle(); verify(running && pc==1 && dt==4,"wait-last-match");
        init(); code[0]=16'h9081; boot(); repeat(2) cycle(); ended(9,"wait-expired");

        init(); code[0]=16'hb000; code[1]=16'hac40; code[2]=16'h40a6;
        available=0; accepted=0; boot(); repeat(17) cycle();
        verify(pc==0 && pop,"get-stall"); pause=1; available=1;
        incoming=32'ha7cdef55; repeat(13) cycle();
        verify(pc==0 && !pop && !push,"pause-get"); step=1; cycle(); step=0; #1;
        verify(pc==1 && !push && {kind,flags,dt,rx}==incoming && tx==85,"step-get");
        pause=0; repeat(23) cycle();
        verify(pc==1 && push && dest==3 && token==32'h07cdef55,"put-stall");
        accepted=1; repeat(2) cycle(); verify(tx==166 && pc==3,"cached-successor");
        init(); code[0]=16'hf100; code[1]=16'h1040; codec_busy=1; boot();
        repeat(7) cycle(); verify(pc==0 && !codec_issue,"codec-stall");
        codec_busy=0; #1; verify(codec_issue && codec_cmd==1,"codec-start");
        cycle(); codec_emit=1; cycle(); verify(!write_pin && pc==1,"emit-block");
        codec_emit=0; cycle(); verify(pc==2,"emit-resume");
        init(); code[0]=16'hb000; available=0; boot(); pause=1;
        stop=1; veto=6; cycle(); ended(6,"paused-abort");
        init(); code[0]=16'hb000; available=0; boot();
        repeat(65535) cycle(); verify(running && pop,"queue-boundary");
        repeat(8) begin pause=1; cycle(); end
        pause=0; cycle(); ended(11,"queue-timeout");
        init(); code[0]=16'ha000; accepted=0; boot();
        repeat(65535) cycle(); accepted=1; cycle();
        verify(pc==1 && running && !fault,"last-credit"); cycle(); ended(0,"recovered");
        init(); code[0]=16'h9090; boot(); repeat(65535) cycle();
        pins=1; cycle(); verify(dt==65535 && flags==3 && pc==1,"elapsed-saturation");
        $display("MATCH %0d",clocks); $finish;
    end
endmodule
