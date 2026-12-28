// SPDX-License-Identifier: Apache-2.0
`default_nettype none
// Raspberry Pi SPI on JA. The four JD pins are the actual bidirectional
// pads for P0..P3. The FTDI UART feeds P4. All unused inputs are tied low.
module omega_arty_link(input wire clk100, arm, inject, uart_rx,
    input wire cs_n, sclk, mosi, output wire miso,
    inout wire [3:0] jd, output wire [3:0] led);
    wire clk,locked;
    arty_clock #(.MULT(9), .DIVIDE(15)) clocks(clk100,clk,locked);
    (* ASYNC_REG="TRUE" *) reg [1:0] enable_sync=0, flip_sync=0;
    always @(posedge clk) begin
        enable_sync<={enable_sync[0],locked && arm};
        flip_sync<={flip_sync[0],inject};
    end
    // Stretch reset on startup and whenever the external host disarms.
    reg [4:0] startup=0;
    always @(posedge clk) begin
        if (!enable_sync[1]) startup<=0;
        else if (!(&startup)) startup<=startup+1'b1;
    end
    wire live=locked && arm && (&startup);
    wire [7:0] out, drive, oe;
    wire [3:0] returned;
    genvar p;
    generate for(p=0;p<4;p=p+1) begin: pad
        IOBUF io(.IO(jd[p]),.I(drive[p]),.T(!(live && oe[p])),.O(returned[p]));
    end endgenerate
    // CS is idle high before ownership and after HALT. A physical pull-up
    // on JD4 is still required if an external peripheral is connected.
    wire selected=oe[3] && !drive[3];
    wire active_clock=oe[1] && drive[1];
    reg old_clock=0;
    reg [6:0] edges=0;
    always @(posedge clk) begin
        old_clock<=active_clock;
        if(!live || !oe[3]) edges<=0;
        else if(selected && old_clock && !active_clock && edges!=127) edges<=edges+1'b1;
    end
    wire flip=flip_sync[1] && selected && active_clock && edges==19;
    wire [7:0] inputs={3'b000,uart_rx,(!oe[3] || returned[3]),
        returned[2],(oe[1] && returned[1]),(returned[0] ^ flip)};
    wire [7:0] host={5'b0,mosi,sclk,cs_n};
    tt_um_ankitraj_interval core(host,out,inputs,drive,oe,1'b1,clk,&startup);
    // No MISO drive outside the transaction, including during reset.
    assign miso=(live && !cs_n) ? out[0] : 1'bz;
    assign led={out[1],flip_sync[1],live,locked};
endmodule
