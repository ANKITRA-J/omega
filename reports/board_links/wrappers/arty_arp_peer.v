// SPDX-License-Identifier: Apache-2.0
`default_nettype none
// Arty A7-35T wrapper (36 MHz, scaled 6.0 Mb/s vs 60 MHz = 10 Mb/s RTL sim)
// for interactive Ethernet ARP (tools/arp10.py) on pi3 where JD is unconnected.
//
// While arm=1, select=0: JA1-4 talks directly to unmodified Omega (0x4f4d).
// While arm=1, select=1: core sees cs_n=1 (undisturbed).
//   - Shifting a 76-byte (608-bit) frame starting with 0xA5 feeds the exact
//     72-byte Ethernet frame LSB-first as ideal Manchester (6 clk/bit: 0=111000,
//     1=000111) onto P4 with P5 framing valid (optionally stretched by signed
//     byte stretch_clks) and captures the raw TX reply from P7, P2^P3, P3.
//   - Shifting 84 bytes starting with 0x00 reads back timing + 72 raw reply bytes.
// No ARP/CRC logic exists in the wrapper; the Pi checks every byte and FCS.
module omega_arty_arp_peer(
    input wire clk100, arm, sel, cs_n, sclk, mosi,
    output wire miso, output wire [3:0] led);

    wire clk, locked;
    arty_clock #(.MULT(9), .DIVIDE(25)) clocks(clk100, clk, locked);

    (* ASYNC_REG="TRUE" *) reg [1:0] arm_s=0, sel_s=0, csn_s=3, sck_s=0, mosi_s=0;
    reg [4:0] startup=0;
    always @(posedge clk) begin
        arm_s  <= {arm_s[0], locked && arm};
        sel_s  <= {sel_s[0], sel};
        csn_s  <= {csn_s[0], cs_n};
        sck_s  <= {sck_s[0], sclk};
        mosi_s <= {mosi_s[0], mosi};
        if (!arm_s[1]) startup <= 0;
        else if (!(&startup)) startup <= startup + 1'b1;
    end
    wire live = locked && arm_s[1] && (&startup);

    wire [7:0] out, drive, oe;
    wire [7:0] local_pads = drive & oe;
    reg rx_data = 0, rx_valid = 0;
    wire [7:0] inputs = {local_pads[7:6], rx_valid, rx_data, local_pads[3:0]};
    tt_um_ankitraj_interval core({5'b0, mosi, sclk, cs_n || sel}, out, inputs,
                                 drive, oe, 1'b1, clk, &startup);

    // TX command (608 bits = 76 bytes):
    //   [607:600]=0xA5, [599:592]=stretch (signed int8), [591:576]=lead_clks,
    //   [575:0]=req_bytes (72 bytes, byte 0 in [575:568]).
    reg [607:0] cmd_sr = 0;
    reg [671:0] ro_sr = 0;
    reg prev_sck = 0, prev_csn = 1;
    reg [10:0] spi_bits = 0;
    reg start_pulse = 0;
    reg signed [7:0] cmd_stretch = 0;
    reg [15:0] cmd_lead = 0;
    reg [575:0] cmd_req = 0;

    localparam ST_IDLE=0, ST_LEAD=1, ST_RX=2, ST_WAIT=3, ST_CAP=4;
    reg [2:0] st = ST_IDLE;
    reg [15:0] rx_cnt = 0, rx_total = 0, wait_cnt = 0, gap_clk = 0, tx_clk = 0, tx_bits = 0;
    reg [9:0] rx_bit_idx = 0;
    reg [2:0] rx_phase = 0;
    reg [2:0] sub = 0;
    reg [5:0] manch_acc = 0;
    reg [5:0] phase_acc = 0;
    reg [7:0] seq = 0;
    reg saw_tx = 0, tx_ovf = 0, oe_err = 0, phase_err = 0, manch_err = 0;
    reg p0_s=0, p1_s=0, p2_s=0, p3_s=0, p6_s=0;
    reg [575:0] reply_bits = 0;
    wire busy = (st != ST_IDLE);

    // Current RX bit from cmd_req (byte 0..71, LSB first inside each byte).
    wire [6:0]  rx_byte_idx = rx_bit_idx[9:3];
    wire [2:0]  rx_bit_in_byte = rx_bit_idx[2:0];
    wire [7:0]  cur_byte = (rx_byte_idx < 7'd72) ? cmd_req[575 - 8*rx_byte_idx -: 8] : 8'd0;
    wire        cur_bit = cur_byte[rx_bit_in_byte];
    // Ideal Manchester: '0' -> 111000, '1' -> 000111; stretched extra clocks drive P4=0.
    wire        cur_manch = (rx_byte_idx < 7'd72) ? (cur_bit ? (rx_phase >= 3'd3) : (rx_phase < 3'd3)) : 1'b0;

    wire [671:0] capture_word = {
        16'h4152,
        {busy, saw_tx, tx_ovf, oe_err, phase_err, manch_err, p1_s, p0_s},
        gap_clk,
        tx_clk,
        tx_bits,
        seq,
        {p6_s, p3_s, p2_s, 5'd0},
        8'd0,
        reply_bits
    };

    always @(posedge clk) begin
        prev_sck <= sck_s[1];
        prev_csn <= csn_s[1];
        start_pulse <= 1'b0;

        if (!arm_s[1]) begin
            spi_bits <= 0; cmd_sr <= 0;
        end else if (sel_s[1]) begin
            if (prev_csn && !csn_s[1]) begin
                ro_sr <= capture_word;
                spi_bits <= 0; cmd_sr <= 0;
            end else if (!csn_s[1]) begin
                if (!prev_sck && sck_s[1]) begin
                    cmd_sr <= {cmd_sr[606:0], mosi_s[1]};
                    if (!(&spi_bits)) spi_bits <= spi_bits + 1'b1;
                end else if (prev_sck && !sck_s[1]) begin
                    ro_sr <= {ro_sr[670:0], 1'b0};
                end
            end else if (!prev_csn && csn_s[1]) begin
                if (spi_bits == 11'd608 && cmd_sr[607:600] == 8'hA5 && !busy) begin
                    cmd_stretch <= cmd_sr[599:592];
                    cmd_lead    <= cmd_sr[591:576];
                    cmd_req     <= cmd_sr[575:0];
                    start_pulse <= 1'b1;
                end
            end
        end

        if (!live) begin
            st <= ST_IDLE; rx_data <= 0; rx_valid <= 0;
            rx_cnt <= 0; rx_bit_idx <= 0; rx_phase <= 0; rx_total <= 0; wait_cnt <= 0;
            gap_clk <= 0; tx_clk <= 0; tx_bits <= 0; seq <= 0;
            sub <= 0; manch_acc <= 0; phase_acc <= 0;
            saw_tx <= 0; tx_ovf <= 0; oe_err <= 0; phase_err <= 0; manch_err <= 0;
            p0_s <= 0; p1_s <= 0; p2_s <= 0; p3_s <= 0; p6_s <= 0;
            reply_bits <= 0;
        end else begin
            if (busy) begin
                if (local_pads[0]) p0_s <= 1'b1;
                if (local_pads[1]) p1_s <= 1'b1;
                if (local_pads[2]) p2_s <= 1'b1;
                if (local_pads[3]) p3_s <= 1'b1;
                if (local_pads[6]) p6_s <= 1'b1;
            end
            case (st)
                ST_IDLE: begin
                    rx_valid <= 0; rx_data <= 0;
                    if (start_pulse) begin
                        wait_cnt <= cmd_lead;
                        rx_cnt <= 0; rx_bit_idx <= 0; rx_phase <= 0;
                        rx_total <= 16'd3456 + {{8{cmd_stretch[7]}}, cmd_stretch};
                        gap_clk <= 0; tx_clk <= 0; tx_bits <= 0;
                        sub <= 0; manch_acc <= 0; phase_acc <= 0;
                        saw_tx <= 0; tx_ovf <= 0; oe_err <= 0; phase_err <= 0; manch_err <= 0;
                        p0_s <= 0; p1_s <= 0; p2_s <= 0; p3_s <= 0; p6_s <= 0;
                        reply_bits <= 0;
                        st <= ST_LEAD;
                    end
                end
                ST_LEAD: begin
                    rx_valid <= 0; rx_data <= 0;
                    if (wait_cnt == 0) begin
                        rx_valid <= 1'b1;
                        rx_data  <= cur_manch; // rx_cnt == 0
                        rx_cnt   <= 16'd1;
                        rx_phase <= 3'd1;
                        rx_bit_idx <= 10'd0;
                        st <= ST_RX;
                    end else wait_cnt <= wait_cnt - 1'b1;
                end
                ST_RX: begin
                    if (rx_cnt >= rx_total) begin
                        rx_valid <= 0; rx_data <= 0;
                        wait_cnt <= 0;
                        st <= ST_WAIT;
                    end else begin
                        rx_valid <= 1'b1;
                        rx_data  <= cur_manch;
                        rx_cnt   <= rx_cnt + 1'b1;
                        if (rx_phase == 3'd5) begin
                            rx_phase <= 3'd0;
                            if (rx_bit_idx < 10'd576) rx_bit_idx <= rx_bit_idx + 1'b1;
                        end else rx_phase <= rx_phase + 1'b1;
                    end
                end
                ST_WAIT: begin
                    rx_valid <= 0; rx_data <= 0;
                    if (local_pads[7]) begin
                        saw_tx <= 1'b1;
                        gap_clk <= wait_cnt;
                        tx_clk <= 16'd1;
                        if (!(oe[7] && oe[3] && oe[2])) oe_err <= 1'b1;
                        phase_acc <= {5'd0, drive[3]};
                        manch_acc <= {5'd0, drive[2] ^ drive[3]};
                        sub <= 3'd1;
                        st <= ST_CAP;
                    end else if (wait_cnt >= 16'd5000) begin
                        seq <= seq + 1'b1;
                        st <= ST_IDLE;
                    end else wait_cnt <= wait_cnt + 1'b1;
                end
                ST_CAP: begin
                    rx_valid <= 0; rx_data <= 0;
                    if (!local_pads[7]) begin
                        if (sub != 0) manch_err <= 1'b1;
                        seq <= seq + 1'b1;
                        st <= ST_IDLE;
                    end else begin
                        tx_clk <= tx_clk + 1'b1;
                        if (!(oe[7] && oe[3] && oe[2])) oe_err <= 1'b1;
                        if (sub == 3'd5) begin
                            if ({phase_acc[4:0], drive[3]} != 6'b111000) phase_err <= 1'b1;
                            if ({manch_acc[4:0], drive[2] ^ drive[3]} != 6'b111000 &&
                                {manch_acc[4:0], drive[2] ^ drive[3]} != 6'b000111)
                                manch_err <= 1'b1;
                            if (tx_bits < 16'd576) begin
                                // Store decoded bit ('1' if 000111, '0' if 111000)
                                reply_bits <= {reply_bits[574:0], ({manch_acc[4:0], drive[2] ^ drive[3]} == 6'b000111)};
                                tx_bits <= tx_bits + 1'b1;
                            end else tx_ovf <= 1'b1;
                            sub <= 0;
                        end else begin
                            phase_acc <= {phase_acc[4:0], drive[3]};
                            manch_acc <= {manch_acc[4:0], drive[2] ^ drive[3]};
                            sub <= sub + 1'b1;
                        end
                        if (tx_clk >= 16'd5000) begin
                            tx_ovf <= 1'b1;
                            seq <= seq + 1'b1;
                            st <= ST_IDLE;
                        end
                    end
                end
            endcase
        end
    end

    assign miso = (!live || cs_n) ? 1'bz : (sel ? ro_sr[671] : out[0]);
    assign led  = {out[1], saw_tx, live, locked};
endmodule
