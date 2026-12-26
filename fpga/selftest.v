// SPDX-License-Identifier: Apache-2.0
// A standalone fixture. The only interfaces to the unmodified core are TT pins.
// Reset low for at least five clocks. Set inject before releasing reset.
`default_nettype none
module omega_selftest(
    input wire clk, rst_n, inject,
    output wire uart, select_n, sck, mosi,
    output reg done, pass, mismatch, error);
    reg [7:0] address;
    `include "boot.vh"
    localparam GAP=0, XFER=1, TRAIL=2, STREAM=3, FINISH=4;
    reg [2:0] state;
    reg [5:0] bit_no;
    reg [12:0] ticks;
    reg [47:0] response;
    reg [31:0] source_crc;
    reg [6:0] edges;
    reg old_sck, fault_mode;
    wire [7:0] drive, enables, out;
    wire [7:0] bus=(drive & enables) | (8'h08 & ~enables);
    assign select_n=bus[3];
    assign sck=bus[1];
    assign mosi=bus[0];
    // Invert only the high phase of sample 19 on the return path to E3.
    wire flip=fault_mode && !select_n && sck && (edges==19);
    wire [7:0] pads={3'b000,uart,select_n,1'b0,sck,mosi ^ flip};
    wire [7:0] host={5'b0,word[bit_no],state==XFER && ticks[2],
                      state!=XFER && state!=TRAIL};
    tt_um_ankitraj_interval core(host,out,pads,drive,enables,1'b1,clk,rst_n);

    function [9:0] octet(input [7:0] data);
        octet={1'b1,data,1'b0};
    endfunction
    // Rightmost start bit first. Exactly 64 core clocks per UART bit.
    localparam [89:0] UART_BITS={octet(8'h73),octet(8'hfd),octet(8'h01),
        octet(8'h81),octet(8'haa),octet(8'h55),octet(8'hff),octet(8'h00),octet(8'h55)};
    reg [89:0] tx;
    assign uart=tx[0];

    always @(posedge clk) begin
        if (!rst_n) begin
            done<=0; pass<=0; mismatch<=0; error<=0;
            address<=0; state<=GAP; ticks<=0; bit_no<=47;
            source_crc<=0; response<=0; tx<={90{1'b1}};
            fault_mode<=inject; old_sck<=0; edges<=0;
        end else if (!done) begin
            ticks<=ticks+1'b1;
            old_sck<=sck;
            if (!select_n && !sck && old_sck) edges<=edges+1'b1;
            if (out[1] || bus[6]) error<=1;
            case (state)
                GAP: if (ticks==15) begin
                    state<=XFER; ticks<=0; bit_no<=47;
                end
                XFER: begin
                    if (ticks[2:0]==3) response<={response[46:0],out[0]};
                    if (ticks[2:0]==7) begin
                        if (bit_no==0) begin state<=TRAIL; ticks<=0; end
                        else bit_no<=bit_no-1'b1;
                    end
                end
                TRAIL: if (ticks==3) begin
                    ticks<=0;
                    address<=address+1'b1;
                    state<=GAP;
                    if (response[47:32]!=16'h4f4d) error<=1;
                    if (address==LAST_LOAD) state<=STREAM;
                    if (address==LAST_LOAD+2 && (response[31:0]&32'hffffff7f)!=32'h10)
                        error<=1;  // sealed and halted, ignore trace wrap
                    if (address==LAST_LOAD+3) source_crc<=response[31:0];
                    if (address==LAST_LOAD+4) state<=FINISH;
                end
                STREAM: begin
                    if (ticks==63) tx<=UART_BITS;
                    else if (&ticks[5:0]) tx<={1'b1,tx[89:1]};
                    if (ticks==6655) begin state<=GAP; ticks<=0; end
                end
                FINISH: begin
                    done<=1;
                    mismatch<=source_crc!=response[31:0];
                    pass<=!error && !out[1] && edges==64 && enables==0 &&
                          source_crc==32'hd1f173d7 && response[31:0]==source_crc;
                    if (edges!=64 || enables!=0 || source_crc!=32'hd1f173d7) error<=1;
                end
                default: begin error<=1; done<=1; end
            endcase
        end
    end
endmodule
