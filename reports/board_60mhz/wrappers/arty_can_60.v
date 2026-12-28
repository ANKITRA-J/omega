// SPDX-License-Identifier: Apache-2.0
`default_nettype none
// CAN bench only. E2 sends the frame. E0/E1 alone decide whether to ACK.
// Sample JA8 before ARM for the path, after ARM for the SPI capture port.
module omega_arty_can(input wire clk100,arm,select,cs_n,sclk,mosi,
    output wire miso, input wire hat_rx, rx_a, rx_b,
    output wire tx_a,tx_b, output wire [3:0] led);
    wire clk,locked;
    arty_clock #(.MULT(9),.DIVIDE(15)) clocks(clk100,clk,locked);
    (* ASYNC_REG="TRUE" *) reg [1:0] armed=0,sel=0,chip_select=3,serial_clock=0;
    reg [4:0] startup=0;
    reg external=0;
    always @(posedge clk) begin
        armed<={armed[0],locked && arm};
        sel<={sel[0],select};
        chip_select<={chip_select[0],cs_n};
        serial_clock<={serial_clock[0],sclk};
        if(!armed[1]) begin
            startup<=0;
            external<=sel[1];
        end else if(!(&startup)) startup<=startup+1'b1;
    end

    wire live=locked && arm && (&startup);
    wire [7:0] out,drive,oe;
    wire [7:0] local_pads=drive & oe;
    wire active=oe[7];
    wire sender=!oe[7] || drive[7];
    wire receiver=!oe[5] || drive[5];
    // No internal path back to RX. On the HAT, JA3 and JB3 share BCM9.
    // In external mode two independent transceivers resolve the bus instead.
    wire a=external ? rx_a : hat_rx;
    wire b=external ? rx_b : hat_rx;
    wire [7:0] inputs={local_pads[7:5],!active || a,local_pads[3:0]};
    tt_um_ankitraj_interval core({5'b0,mosi,sclk,cs_n || select},out,inputs,
                                 drive,oe,1'b1,clk,&startup);
    assign tx_a=live && external ? receiver : 1'bz;
    assign tx_b=live && external ? sender : 1'bz;
    assign led={out[1],external,live,locked};

    // Passive observation, 36 MHz / 72 = 500 kbit/s. Sample both return
    // paths at 75% of each cell. Retain the complete de-stuffed strobe data.
    (* ASYNC_REG="TRUE" *) reg [1:0] sample_a=3,sample_b=3;
    reg [143:0] sent,returned_a,returned_b,ack;
    reg [103:0] decoded;
    reg [7:0] cells,strobes,phase;
    reg [15:0] first,last,width,cycles;
    reg seen,old_strobe,irq,overlap,illegal,overflow;
    always @(posedge clk) begin
        sample_a<={sample_a[0],a};
        sample_b<={sample_b[0],b};
        if(!live) begin
            sent<=0; returned_a<=0; returned_b<=0; ack<=0; decoded<=0;
            cells<=0; strobes<=0; phase<=0; cycles<=0;
            first<=16'hffff; last<=16'hffff; width<=0;
            seen<=0; old_strobe<=0; irq<=0; overlap<=0; illegal<=0; overflow<=0;
        end else begin
            old_strobe<=local_pads[1];
            if(out[1]) irq<=1;
            if(oe[5] && (drive[5] || !active)) illegal<=1;
            if(active) begin
                seen<=1;
                if(!chip_select[1]) overlap<=1;
                cycles<=cycles+1'b1;
                phase<=phase==119 ? 0 : phase+1'b1;
                if(!receiver) begin
                    if(width==0) first<=cycles;
                    last<=cycles;
                    width<=width+1'b1;
                end
                if(local_pads[1] && !old_strobe) begin
                    decoded<={decoded[102:0],local_pads[0]};
                    strobes<=strobes+1'b1;
                    if(strobes>=104) overflow<=1;
                end
                if(phase==90) begin
                    cells<=cells+1'b1;
                    sent<={sent[142:0],sender};
                    returned_a<={returned_a[142:0],sample_a[1]};
                    returned_b<={returned_b[142:0],sample_b[1]};
                    ack<={ack[142:0],!receiver};
                    if(cells>=144) overflow<=1;
                end
            end
        end
    end

    // Read the stable record with a separate, mode-0 transfer. Capture
    // clocks are isolated from the core's 48-bit host command parser.
    wire [7:0] flags={2'b0,overflow,illegal,overlap,irq,external,seen && !active};
    reg [807:0] record;
    reg old_sclk;
    always @(posedge clk) begin
        old_sclk<=serial_clock[1];
        if(chip_select[1] || !sel[1])
            record<={16'hca50,8'd1,flags,cells,strobes,phase,8'd0,
                     first,width,last,cycles,sent,returned_a,returned_b,ack,decoded};
        else if(old_sclk && !serial_clock[1]) record<={record[806:0],1'b0};
    end
    assign miso=!live ? 1'bz :
                !cs_n ? (select ? record[807] : out[0]) :
                active && !external ? (sender && receiver) : 1'bz;
endmodule
