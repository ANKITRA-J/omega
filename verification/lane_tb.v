// SPDX-License-Identifier: Apache-2.0
`timescale 1ns/1ps
`default_nettype none
// Synchronous SRAM, fixed input pins, always-available queue endpoints.
// Observe only the architectural outputs and issue strobes of omega_engine.
module lane_tb;
    reg clk=0,reset=0,start=0;
    reg [15:0] code [0:255];
    reg [8:0] len;
    reg [15:0] word,pins,lo,hi,slew;
    reg [7:0] bias;
    reg [31:0] incoming;
    wire [7:0] fetch,pc,rx,tx;
    wire running,wr,push,pop;
    wire [3:0] fault,pin;
    wire [1:0] action,dest;
    wire [31:0] token;
    wire [15:0] dt,period,dt_min,dt_max,margin;
    wire [4:0] flags;
    wire [2:0] kind;
    omega_engine subject(.clk(clk),.reset(reset),.start(start),.pause(1'b0),
        .step(1'b0),.program_write(1'b0),.program_addr(8'b0),.length(len),
        .instr(word),.pins(pins),.lower(lo),.upper(hi),.slew(slew),.bias(bias),
        .stop(1'b0),.veto(4'b0),.accepted(1'b1),.available(1'b1),.incoming(incoming),
        .push(push),.pop(pop),.dest(dest),.token(token),.write_pin(wr),
        .pin(pin),.action(action),.has_codec(1'b0),.codec_busy(1'b0),
        .codec_emit(1'b0),.codec_fault(1'b0),.decoded(1'b0),.stuffed(1'b0),.crc(32'b0),
        .fetch(fetch),.pc(pc),.running(running),.fault(fault),.dt(dt),.period(period),
        .dt_min(dt_min),.dt_max(dt_max),.rx(rx),.tx(tx),.flags(flags),.kind(kind),.margin(margin));
    always @(posedge clk) word<=code[fetch];
    task automatic tick;
        begin #5; clk=1; #5; clk=0; end
    endtask
    integer f,g,i,n,c;
    initial begin
        f=$fopen("programs.txt","r");
        g=$fopen("cycles.txt","w");
        if (!f || !g) $fatal(1,"test files unavailable");
        while($fscanf(f,"%h %h %h %h %h %h %h",len,pins,lo,hi,slew,bias,incoming)==7) begin
            for(i=0;i<len;i=i+1) begin
                n=$fscanf(f,"%h",code[i]);
                if(n!=1) $fatal(1,"truncated image");
            end
            reset=1; tick(); reset=0; start=1; tick(); start=0; #1;
            // Include the halted sample. Icarus 12 supports named-block exit.
            begin : sample_program
                for(c=0;c<=2048;c=c+1) begin
                    $fdisplay(g,"%h",{running,pc,fault,tx,rx,flags,kind,dt,period,dt_min,dt_max,margin,
                        wr,wr?{pin,action}:6'b0,push,push?{dest,token}:34'b0,pop});
                    if(!running) disable sample_program;
                    tick();
                end
            end
            if(running) $fatal(1,"engine timeout");
        end
        $fclose(f); $fclose(g);
    end
endmodule
