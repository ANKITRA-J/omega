// SPDX-License-Identifier: Apache-2.0
`default_nettype none
module omega_arty(input wire clk100, restart, inject, output wire [7:0] led);
    wire clk,ready;
    arty_clock clocks(clk100,clk,ready);
    // Use the exact same button synchronizers and diagnostic fixture as ULX3S.
    omega_ulx3s board(clk,restart || !ready,inject,led);
endmodule
