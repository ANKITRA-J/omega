// SPDX-License-Identifier: Apache-2.0
`timescale 1ns/1ps
`default_nettype none
module selftest_tb;
    reg clk=0, rst_n=0, inject=0;
    wire uart, select_n, sck, mosi, done, pass, mismatch, error;
    omega_selftest dut(clk,rst_n,inject,uart,select_n,sck,mosi,done,pass,mismatch,error);
    wire [7:0] led;
    omega_ulx3s board(clk,!rst_n,inject,led);
    always #20 clk=!clk;
    integer bits, cycles;
    reg [63:0] capture;
    reg prev;
    task automatic verify(input bad);
        begin
            rst_n=0; inject=bad;
            repeat(8) @(negedge clk);
            rst_n=1; bits=0; cycles=0; capture=0; prev=0;
            while (!done && cycles<100000) begin
                @(negedge clk);
                cycles=cycles+1;
                if (!select_n && sck && !prev) begin
                    capture={capture[62:0],mosi};
                    bits=bits+1;
                end
                prev=sck;
            end
            if (done!==1 || error!==0 || pass!==!bad || mismatch!==bad ||
                bits!=64 || capture!==64'h00ff55aa8101fd73 ||
                dut.response[31:0] !== (bad ? 32'h67b0b9e0 : 32'hd1f173d7))
                $fatal(1,"bad self-test %h flags %b reply %h",capture,{done,pass,mismatch,error},dut.response);
            // The physical wrapper synchronizes the two buttons and stretches
            // reset at startup. Check the latched LED result after that delay.
            repeat(80) @(negedge clk);
            if (led[3:0] !== (bad ? 4'b0101 : 4'b0011))
                $fatal(1,"bad board LED result %b",led);
            $display("inject=%b cycles=%0d SPI=%h input_crc=%h readback_crc=%h pass=%b mismatch=%b",
                     bad,cycles,capture,dut.source_crc,dut.response[31:0],pass,mismatch);
        end
    endtask
    initial begin
        verify(0);
        verify(1);
        verify(0);
        $finish;
    end
endmodule
