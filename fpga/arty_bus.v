// SPDX-License-Identifier: Apache-2.0
`default_nettype none
// 36 MHz board adapter. JA8 selects the digital interface while disarmed.
// External transceivers are required. No protocol state machine in the wrapper.
module omega_arty_bus(input wire clk100, arm, usb, cs_n, sclk, mosi,
    output wire miso, inout wire [3:0] jd, output wire [3:0] led);
    wire clk,locked;
    arty_clock #(.MULT(9),.DIVIDE(25)) clocks(clk100,clk,locked);
    (* ASYNC_REG="TRUE" *) reg [1:0] armed=0, mode=0;
    reg [4:0] startup=0;
    reg is_usb=0;
    always @(posedge clk) begin
        armed<={armed[0],locked && arm};
        mode<={mode[0],usb};
        if(!armed[1]) begin
            startup<=0;
            is_usb<=mode[1];
        end else if(!(&startup)) startup<=startup+1'b1;
    end
    wire live=locked && arm && (&startup);
    wire [7:0] out, drive, oe;
    wire [3:0] returned;
    wire transmit=oe[0] && oe[1];
    // CAN JD1 RXD, JD2 TXD, JD3 data, JD4 strobe. A released TXD is recessive.
    // USB JD1 D-, JD2 D+, JD3 TX enable, JD4 reports exhausted.
    wire [3:0] levels=is_usb ? {drive[6],transmit,drive[1:0]} :
                               {drive[1:0],!oe[5] || drive[5],1'b0};
    wire [3:0] enables=is_usb ? {2'b11,{2{transmit}}} : 4'b1110;
    genvar p;
    generate for(p=0;p<4;p=p+1) begin: pad
        IOBUF io(.IO(jd[p]),.I(levels[p]),.T(!(live && enables[p])),.O(returned[p]));
    end endgenerate
    wire [7:0] local_pads=drive & oe;
    wire [7:0] inputs=is_usb ? {local_pads[7:2],returned[1:0]} :
                              {local_pads[7:5],returned[0],local_pads[3:0]};
    tt_um_ankitraj_interval core({5'b0,mosi,sclk,cs_n},out,inputs,drive,oe,1'b1,clk,&startup);
    assign miso=(live && !cs_n) ? out[0] : 1'bz;
    assign led={out[1],is_usb,live,locked};
endmodule
