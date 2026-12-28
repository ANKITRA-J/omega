// SPDX-License-Identifier: Apache-2.0
// One vector per synchronous sample. Compare only defined interface fields.
`timescale 1ns/1ps
`default_nettype none
module vectors_tb;
    reg clk=0;
    integer fd, rows, n, i;
`ifdef FABRIC
    localparam WI=145, WO=148, BEFORE=1;
    reg initializing=1;
    reg [WI-1:0] stim={WI{1'b1}};
    reg [WO-1:0] expected,mask;
    wire [WO-1:0] actual;
    wire reset;
    wire [3:0] push,pop,granted,valid;
    wire [7:0] destinations;
    wire [127:0] words,heads;
    wire [11:0] fill;
    omega_fabric dut(.*);
    assign {reset,push,pop,destinations,words}=stim;
    assign actual={granted,valid,fill,heads};
`elsif HOST
    localparam WI=35, WO=83, BEFORE=0;
    reg initializing=1;
    reg [WI-1:0] stim={WI{1'b1}};
    reg [WO-1:0] expected,mask;
    wire [WO-1:0] actual;
    wire cs_n,sck,mosi,miso,valid,bad;
    wire [31:0] reply,digest;
    wire [47:0] packet;
    omega_host dut(.reset(initializing),.*);
    assign {cs_n,sck,mosi,reply}=stim;
    assign actual={miso,valid,bad,packet,digest};
`elsif CODEC
    localparam WI=111, WO=43, BEFORE=0;
    reg initializing=1;
    reg [WI-1:0] stim={WI{1'b1}};
    reg [WO-1:0] expected,mask;
    wire [WO-1:0] actual;
    wire reset,kill,issue,bit_in,sample,busy,fault,emit,decoded,stuffer;
    wire [2:0] command,limit;
    wire [3:0] pin,dest;
    wire [1:0] action;
    wire [31:0] poly,seed,shape,crc;
    omega_codec dut(.*);
    assign {reset,kill,issue,bit_in,sample,command,pin,poly,seed,shape,limit}=stim;
    assign actual={crc,busy,fault,emit,dest,action,decoded,stuffer};
`elsif GUARD
    localparam WI=894, WO=57, BEFORE=1;
    reg initializing=1;
    reg [WI-1:0] stim={WI{1'b1}};
    reg [WO-1:0] expected,mask;
    wire [WO-1:0] actual;
    wire reset,active,freeze;
    wire [335:0] rules;
    wire [511:0] table_bits;
    wire [7:0] sense,action;
    wire [3:0] request,release_lane,policy_abort,veto,state,abort_mask;
    wire [15:0] target,causes;
    wire [13:0] drive,oe;
    omega_guard dut(.*);
    omega_policy policy(.*);
    assign {reset,rules,request,release_lane,policy_abort,target,action,active,table_bits,sense}=stim;
    assign actual={drive,oe,veto,causes,state,abort_mask,freeze};
`endif
    task automatic compare;
        if ((actual & mask) !== (expected & mask)) begin
`ifdef CODEC
            if (stim[110] || stim[109]) $display("MISMATCH reset-ports %0d",i);
            else $display("MISMATCH interface %0d",i);
`else
            $display("MISMATCH interface %0d",i);
`endif
            $finish;
        end
    endtask
    initial begin
        fd=$fopen("vectors.txt","r");
        if(!fd || $fscanf(fd,"%d",rows)!=1 || rows<1) $fatal(1,"Missing vectors");
        #1; clk=1; #1; clk=0; initializing=0;
`ifdef HOST
        // Same reset-packet contract as formal/host.sv plus the dedicated MISO port.
        if ({miso,valid,bad,packet,digest} !== {3'b000,48'b0,32'hffffffff}) begin
            $display("MISMATCH reset-ports 0");
            $finish;
        end
`endif
        for(i=0;i<rows;i=i+1) begin
            n=$fscanf(fd,"%h %h %h",stim,expected,mask);
            if(n!=3) $fatal(1,"Truncated row");
            #1; if(BEFORE) compare();
            clk=1; #1; clk=0;
            if(!BEFORE) compare();
        end
        $display("MATCH %0d",rows);
        $finish;
    end
endmodule
