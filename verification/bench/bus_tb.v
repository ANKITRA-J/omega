// SPDX-License-Identifier: Apache-2.0
`timescale 1ns/1ps
`default_nettype none
// Functional PLL and I/O models for this 36 MHz target only.
module PLLE2_BASE #(parameter real CLKIN1_PERIOD=0.0, parameter DIVCLK_DIVIDE=1,
    parameter CLKFBOUT_MULT=1, CLKOUT0_DIVIDE=1)
    (input wire CLKIN1,CLKFBIN,RST,PWRDWN,
     output wire CLKFBOUT,CLKOUT1,CLKOUT2,CLKOUT3,CLKOUT4,CLKOUT5,
     output reg CLKOUT0=0, LOCKED=0);
    initial begin
        if(CLKIN1_PERIOD!=10.0 || DIVCLK_DIVIDE!=1 || CLKFBOUT_MULT!=9 || CLKOUT0_DIVIDE!=25)
            $fatal(1,"Wrong PLL configuration");
        repeat(64) @(posedge CLKIN1);
        LOCKED=1;
    end
    always #13.889 CLKOUT0=~CLKOUT0;
    assign CLKFBOUT=CLKIN1;
endmodule
module BUFG(input wire I,output wire O);
    assign O=I;
endmodule
module IOBUF(input wire I,T,output wire O,inout wire IO);
    assign IO=T?1'bz:I;
    assign O=IO;
endmodule

module bus_tb;
    reg clk100=0, arm=0, usb=`USB, cs_n=1, sclk=0, mosi=0;
    always #5 clk100=~clk100;
    wire miso;
    wire [3:0] jd,led;
    reg [2:0] peer=0;
    // Host releases both wires during the device response. Pull to J.
    assign (weak1,weak0) jd[1:0]=arm && usb ? 2'b01 : 2'bzz;
    assign jd[1:0]=(!arm || !peer[2]) ? 2'bzz :
                   (usb ? peer[1:0] : {1'bz,peer[0]});
    omega_arty_bus dut(clk100,arm,usb,cs_n,sclk,mosi,miso,jd,led);
    task automatic spi(input [47:0] tx,output [31:0] data);
        integer i;
        reg [47:0] reply;
        begin
            cs_n=0;
            for(i=47;i>=0;i=i-1) begin
                mosi=tx[i]; #150; reply[i]=miso; sclk=1; #150; sclk=0;
            end
            #150; cs_n=1; #400;
            if(reply[47:32]!==16'h4f4d) $fatal(1,"Bad host signature %h",reply);
            data=reply[31:0];
        end
    endtask
    reg [47:0] frames [0:`NFRAMES-1];
    reg [2:0] stimulus [0:`CYCLES-1];
    reg [31:0] status;
    integer i,fd;
    initial begin
        $readmemh("boot.hex",frames);
        $readmemh("stimulus.hex",stimulus);
        fd=$fopen("capture.hex","w");
        #3000;
        if(jd!==4'bzzzz || miso!==1'bz) $fatal(1,"Startup drive");
        if(!usb) peer=5;
        arm=1; #3000;
        if(led!=={1'b0,usb,2'b11}) $fatal(1,"Startup state %b",led);
        for(i=0;i<`NFRAMES;i=i+1) spi(frames[i],status);
        @(negedge dut.clk);
        for(i=0;i<`CYCLES;i=i+1) begin
            peer=stimulus[i];
            @(negedge dut.clk);
            if(usb && peer[2] && jd[2]) $fatal(1,"USB turnaround overlap");
            if(led[3]!==1'b0 || miso!==1'bz) $fatal(1,"Unexpected IRQ or MISO drive");
            $fdisplay(fd,"%h",jd);
        end
        $fclose(fd);
        spi(48'h600000000000,status);
        spi(0,status);
        if((status & ~32'h80)!==(usb ? 32'h1f : 32'h13)) $fatal(1,"Status %h",status);
        arm=0; #5;
        if(jd!==4'bzzzz || miso!==1'bz) $fatal(1,"Output during disarm");
        $finish;
    end
endmodule
