// SPDX-License-Identifier: Apache-2.0
`timescale 1ns/1ps
`default_nettype none
module spi_tb;
    reg clk=0, rst_n=0;
    reg [7:0] host=1, pads=8;
    wire [7:0] status, drive, oe;
    tt_um_ankitraj_interval core(.ui_in(host),.uo_out(status),.uio_in(pads),
        .uio_out(drive),.uio_oe(oe),.ena(1'b1),.clk(clk),.rst_n(rst_n));
    always #8.333 clk=!clk;
    reg [47:0] rom [0:`BOOT_SIZE-1];
    task automatic send(input [47:0] w);
        integer i;
        begin
            for(i=47;i>=0;i=i-1) begin
                host={5'b0,w[i],2'b00};
                repeat (3) @(negedge clk);
                host[1]=1;
                repeat (3) @(negedge clk);
            end
            host[1]=0;
            repeat (3) @(negedge clk);
            host=1;
            repeat (8) @(negedge clk);
        end
    endtask
`ifdef PILOT
    localparam integer LAST=7;
`else
    localparam integer LAST=256;
`endif
    integer a,b,h;
    reg [7:0] tx,want,rx;
    initial begin
`ifdef TIMED
        $sdf_annotate("cells.sdf",core);
`endif
        $readmemh("boot.hex",rom);
        repeat (12) @(negedge clk);
        rst_n=1;
        repeat (8) @(negedge clk);
        for (a=0;a<`BOOT_SIZE;a=a+1) send(rom[a]);
        want=8'ha5;
        for (a=0;a<=LAST;a=a+1) begin
            h=10+(a%21);
`ifdef PILOT
            h=10+((a*9)%21);
`endif
            tx=(a*73+29)&255;
            repeat (15) @(negedge clk);
            if (oe!==0 || status[1]!==0) $fatal(1,"Idle %d oe=%h",a,oe);
            pads=0;
            for (b=7;b>=0;b=b-1) begin
                pads[0]=tx[b];
                repeat (h) @(negedge clk);
                if (oe!==4 || status[1]!==0) $fatal(1,"Direction %d.%d",a,b);
                rx[b]=drive[2];
                pads[1]=1;
                repeat (h) @(negedge clk);
                if (oe!==4 || drive[2]!==rx[b]) $fatal(1,"Unstable %d.%d",a,b);
                pads[1]=0;
            end
            if (rx!==want) $fatal(1,"Byte %d got %h expected %h",a,rx,want);
            want=tx;
            repeat (12) @(negedge clk);
            pads=8;
        end
        repeat (15) @(negedge clk);
        if (oe!==0 || status[1]!==0) $fatal(1,"Did not release");
`ifdef PILOT
        $display("PASS SPI target pilot 8 frames, 7 previous byte replies");
`else
        $display("PASS SPI target 257 frames, all 256 previous byte replies, half cycles 10..30");
`endif
        $finish;
    end
endmodule
