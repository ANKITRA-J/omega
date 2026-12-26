// SPDX-License-Identifier: Apache-2.0
`default_nettype none
module omega_ulx3s(input wire clk,restart,inject, output wire [7:0] led);
    (* async_reg="true" *) reg [1:0] buttons_d=0, buttons=0;
    reg [5:0] delay=0;
    always @(posedge clk) begin
        buttons_d<={inject,restart};
        buttons<=buttons_d;
        if (buttons[0]) delay<=0;
        else if (!(&delay)) delay<=delay+1'b1;
    end
    wire uart,select_n,sck,mosi,done,pass,mismatch,error;
    omega_selftest fixture(clk,&delay,buttons[1],uart,select_n,sck,mosi,
                           done,pass,mismatch,error);
    assign led={uart,select_n,sck,mosi,error,mismatch,pass,done};
endmodule
