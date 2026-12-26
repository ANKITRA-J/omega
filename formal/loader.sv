// SPDX-License-Identifier: Apache-2.0
// Input abstraction is one arbitrary decoded frame per clock. The host proof
// supplies mutual exclusion of valid and bad. All SRAM reads are unconstrained.
module loader_proof(input clk);
    (* anyseq *) reg [7:0] ui,io;
    (* anyseq *) reg enable,reset_n;
    reg initialized=0;
    wire [7:0] uo,out,oe;
    wire clear,started,sealed,load_error,valid,bad,launch;
    wire [47:0] packet;
    wire [31:0] digest;
    wire [3:0] running,writes,we,start;
    wire [335:0] rules;
    tt_um_ankitraj_interval chip(.clk(clk),.ui_in(ui),.uio_in(io),
        .ena(enable),.rst_n(initialized && reset_n),.uo_out(uo),
        .uio_out(out),.uio_oe(oe),.clear(clear),.started(started),
        .sealed(sealed),.load_error(load_error),.valid(valid),.bad(bad),
        .launch(launch),.packet(packet),.digest(digest),.running(running),
        .writes(writes),.we(we),.start(start),.rules(rules));
    always @(posedge clk) begin
        initialized<=1;
        assume(!(valid && bad));
        if(initialized) begin
            if(!started) assert(!running && !oe && !out && !uo[7:2]);
            if(started) assert(sealed && !start && !we);
            if(sealed) assert(!writes);
            if(load_error || !sealed || clear) assert(!start);
            if(launch) assert(valid && packet[47:44]==4 && sealed && !load_error && !started && |start);
            if($past(clear)) begin
                assert(!started && !sealed && !load_error && !running && !we);
                assert(!oe && !out && !uo[7:2] && !rules);
            end else begin
                if(sealed && !$past(sealed))
                    assert($past(valid && packet[47:44]==3 && packet[31:0]==digest && !load_error));
                if(started && !$past(started)) assert($past(launch));
                if($past(sealed)) assert(sealed && rules==$past(rules));
                if($past(load_error)) assert(load_error);
            end
            cover(|oe && started);
            cover(load_error && !started && !oe);
        end
    end
endmodule
