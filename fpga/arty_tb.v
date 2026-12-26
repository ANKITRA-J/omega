// SPDX-License-Identifier: Apache-2.0
`timescale 1ns/1ps
`default_nettype none
// Functional models for this bench only. No jitter or analog PLL behavior.
module PLLE2_BASE #(
    parameter real CLKIN1_PERIOD=0.0, parameter DIVCLK_DIVIDE=1,
    parameter CLKFBOUT_MULT=1, CLKOUT0_DIVIDE=1)
    (input wire CLKIN1,CLKFBIN,RST,PWRDWN,
     output wire CLKFBOUT,CLKOUT0,CLKOUT1,CLKOUT2,CLKOUT3,CLKOUT4,CLKOUT5,LOCKED);
    reg [5:0] edges=0;
    reg [1:0] divider=0;
    initial if (CLKIN1_PERIOD!=10.0 || DIVCLK_DIVIDE!=1 ||
                CLKFBOUT_MULT!=10 || CLKOUT0_DIVIDE!=40) $fatal(1,"PLL mismatch");
    always @(posedge CLKIN1) begin
        divider<=divider+1;
        if(!(&edges)) edges<=edges+1;
    end
    assign CLKOUT0=divider[1];
    assign LOCKED=&edges;
    assign CLKFBOUT=CLKIN1;
endmodule
module BUFG(input wire I,output wire O);
    assign O=I;
endmodule
module IOBUF(input wire I,T,output wire O,inout wire IO);
    assign IO=T?1'bz:I;
    assign O=IO;
endmodule

module arty_tb;
    `include "link.vh"
    reg clk=0, arm=0, inject=0, uart=1, cs_n=1, sclk=0, mosi=0;
    wire miso;
    wire [3:0] jd,led;
    omega_arty_link link(clk,arm,inject,uart,cs_n,sclk,mosi,miso,jd,led);
    reg [47:0] frames [0:NFRAMES-1];
    reg [63:0] observed;
    integer samples;
    always #5 clk=!clk;
    always @(posedge jd[1]) if(jd[3]===0) begin
        observed={observed[62:0],jd[0]};
        samples=samples+1;
    end
    always @(negedge clk) begin
        #1; // Sample the settled tri-state drivers after CS changes.
        if((!arm || cs_n) && miso!==1'bz) $fatal(1,"MISO contention");
        if(!arm && jd!==4'bzzzz) $fatal(1,"drive while disarmed");
    end
    task automatic transfer(input [47:0] tx,output [31:0] rx);
        integer i;
        reg [47:0] reply;
        begin
            cs_n=0;
            for(i=47;i>=0;i=i-1) begin
                mosi=tx[i];
                #500; reply[i]=miso; sclk=1;
                #500; sclk=0;
            end
            #500; cs_n=1; #1000;
            if(reply[47:32]!==16'h4f4d) $fatal(1,"SPI signature %h",reply);
            rx=reply[31:0];
        end
    endtask
    task automatic send_uart(input [7:0] data);
        reg [9:0] bits;
        integer i;
        begin
            bits={1'b1,data,1'b0};
            for(i=0;i<10;i=i+1) begin uart=bits[i]; #8681; end
        end
    endtask
    task automatic verify(input bad,input [63:0] payload,input [31:0] expected,input [31:0] returned);
        reg [31:0] unused,status,src_crc,pad_crc;
        integer i;
        begin
            inject=bad;
            #4000; arm=1; #4000;
            if(led!=={1'b0,bad,2'b11}) $fatal(1,"startup %b",led);
            samples=0; observed=0;
            for(i=0;i<NFRAMES;i=i+1) transfer(frames[i],unused);
            // Longer than the unscaled WAIT timeout at 25 MHz.
            #3100000;
            send_uart(8'h55); send_uart(8'h55);
            for(i=7;i>=0;i=i-1) send_uart(payload[8*i+:8]);
            #150000;
            transfer(48'h600000000000,unused);
            transfer(48'h680700000000,status);
            transfer(48'h6c0700000000,src_crc);
            transfer(0,pad_crc);
            $display("inject=%d SPI=%h edges=%0d status=%h E2=%h E3=%h",
                     bad,observed,samples,status,src_crc,pad_crc);
            if(samples!=64 || observed!==payload || (status&32'hffffff7f)!==32'h10 ||
               src_crc!==expected || pad_crc!==returned || led[3]!==0 ||
               jd!==4'bzzzz) $fatal(1,"bad protocol result");
            arm=0; #2000;
        end
    endtask
    initial begin
        $readmemh("build/link.hex",frames);
        verify(0,64'h00ff55aa8101fd73,32'hd1f173d7,32'hd1f173d7);
        verify(1,64'h0123456789abcdef,32'h09eede06,32'hbfaf1431);
        verify(0,64'h0123456789abcdef,32'h09eede06,32'h09eede06);
        $finish;
    end
endmodule
module arty_buttons_tb;
    reg clk=0,restart=0,inject=0;
    wire [7:0] led;
    omega_arty dut(clk,restart,inject,led);
    always #5 clk=!clk;
    task automatic verify(input bad);
        begin
            restart=1; inject=bad; #10000; restart=0;
            #2400000;
            if(led[3:0] !== (bad ? 4'b0101 : 4'b0011)) $fatal(1,"bad LEDs %b",led);
            $display("inject=%b LEDs=%b",bad,led[3:0]);
        end
    endtask
    initial begin
        verify(0); verify(1); verify(0); $finish;
    end
endmodule
