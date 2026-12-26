// SPDX-License-Identifier: Apache-2.0
`timescale 1ns/1ps
`default_nettype none
module timed_tb;
    reg clk=0, rst_n=0, inject=0;
    wire uart, select_n, sck, mosi, done, pass, mismatch, error;
    omega_selftest fixture(clk,rst_n,inject,uart,select_n,sck,mosi,done,pass,mismatch,error);
    always #8.333 clk=!clk;
    integer bits, cycles;
    reg [63:0] capture;
    reg prev;
    task automatic verify(input bad);
        begin
            rst_n=0; inject=bad;
            repeat(12) @(negedge clk);
            rst_n=1; bits=0; cycles=0; capture=0; prev=0;
            while (done===0 && cycles<90000) begin
                @(negedge clk);
                cycles=cycles+1;
                if (!select_n && sck && !prev) begin
                    capture={capture[62:0],mosi};
                    bits=bits+1;
                end
                prev=sck;
                if(error!==0) $fatal(1,"Error at cycle %d, frame %d, reply %h",cycles,fixture.address,fixture.response);
            end
            if (done!==1 || pass!==!bad || mismatch!==bad ||
                bits!=64 || capture!==64'h00ff55aa8101fd73 ||
                fixture.source_crc!==32'hd1f173d7 ||
                fixture.response[31:0] !== (bad ? 32'h67b0b9e0 : 32'hd1f173d7))
                $fatal(1,"Bad burst %h flags %b reply %h",capture,{done,pass,mismatch,error},fixture.response);
            $display("inject=%b cycles=%0d SPI=%h CRC=%h readback=%h",bad,cycles,capture,fixture.source_crc,fixture.response[31:0]);
        end
    endtask
    initial begin
        $sdf_annotate("cells.sdf",fixture.core);
        $display("Finished annotation");
        verify(0);
        verify(1);
        $display("Timed bursts passed");
        $finish;
    end
endmodule
