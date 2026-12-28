// SPDX-License-Identifier: Apache-2.0
// External word-level scoreboard. A full FIFO grants no write on its pop edge.
`timescale 1ns/1ps
`default_nettype none
module fabric_tb;
    reg clk=0,reset=1;
    reg [3:0] push=0, pop=0;
    reg [7:0] dest=0;
    reg [127:0] data=0;
    wire [127:0] heads;
    wire [3:0] grant,valid;
    wire [11:0] fill;
    reg [3:0] expected_grant,expected_valid;
    reg [11:0] expected_fill;
    reg [127:0] expected_heads;
    integer fd, rows, n, c, k;
    omega_fabric fabric(clk,reset,push,pop,dest,data,grant,valid,heads,fill);
    initial begin
        fd=$fopen("fabric.txt","r");
        if (!fd || $fscanf(fd,"%d",rows)!=1 || rows<1) $fatal(1,"Missing vectors");
        #5 clk=1; #5 clk=0;
        for(c=0;c<rows;c=c+1) begin
            n=$fscanf(fd,"%h %h %h %h %h %h %h %h %h",
                reset,push,pop,dest,data,expected_grant,expected_valid,expected_fill,expected_heads);
            if(n!=9) $fatal(1,"Truncated row %d",c);
            #4;
            if({grant,valid,fill}!=={expected_grant,expected_valid,expected_fill})
                $fatal(1,"Traffic mismatch at %0d: %h %h %h vs %h %h %h",c,
                       grant,valid,fill,expected_grant,expected_valid,expected_fill);
            for(k=0;k<4;k=k+1)
                if(valid[k] && heads[k*32+:32]!==expected_heads[k*32+:32])
                    $fatal(1,"Wrong token %0d in lane %0d",c,k);
            #1 clk=1; #5 clk=0;
        end
        if(fill!==0) $fatal(1,"Expected empty queues");
        $display("PASS %0d fabric cycles, grants, occupancy and every valid head",rows);
        $finish;
    end
endmodule
