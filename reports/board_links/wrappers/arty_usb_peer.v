// SPDX-License-Identifier: Apache-2.0
`default_nettype none
// Arty A7-35T wrapper (36 MHz) for interactive USB Low-Speed interrupt IN
// (tools/usb_in.py --mhz 36, 24 clk/bit = 1.5 Mb/s) on pi3 where JD is unconnected.
//
// While arm=1, select=0: JA1-4 talks directly to unmodified Omega (0x4f4d).
// While arm=1, select=1: core sees cs_n=1 (undisturbed).
//   - Shifting a 32-byte frame starting with 0xA5 triggers one USB transaction
//     on rising cs_n (driving P0=D-, P1=D+ via an on-FPGA host peer).
//   - Shifting 42 bytes starting with 0x00 (or 0x5A) reads back the raw capture.
// No protocol decode happens inside the FPGA; raw 2-bit NRZI cells are returned
// for independent decoding on the Pi.
module omega_arty_usb_peer(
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

    // Core interface (P0=D-, P1=D+, idle J is P1:P0 = 2'b01).
    wire [7:0] out, drive, oe;
    wire [7:0] local_pads = drive & oe;
    reg [1:0] host_bus = 2'b01;
    wire dev_tx = oe[0] || oe[1];
    wire [1:0] bus_line = {oe[1] ? drive[1] : host_bus[1],
                           oe[0] ? drive[0] : host_bus[0]};
    wire [7:0] inputs = {local_pads[7:2], bus_line};
    tt_um_ankitraj_interval core({5'b0, mosi, sclk, cs_n || sel}, out, inputs,
                                 drive, oe, 1'b1, clk, &startup);

    // SPI command / readout shifter active when sel=1.
    // TX command (256 bits): [255:248]=0xA5, [247:240]=tx_len, [239:232]=ack_len,
    //   [231:224]=flags_in (bit0=wait_resp), [223:104]=tx_cells (60x2b),
    //   [103:40]=ack_cells (32x2b), [39:0]=0.
    reg [255:0] cmd_sr = 0;
    reg [335:0] ro_sr = 0;
    reg prev_sck = 0, prev_csn = 1;
    reg start_pulse = 0;
    reg [7:0] cmd_tx_len = 0, cmd_ack_len = 0, cmd_flags = 0;
    reg [119:0] cmd_tx_cells = 0;
    reg [63:0] cmd_ack_cells = 0;
    reg [9:0] spi_bits = 0;

    // Peer FSM capture registers.
    localparam ST_IDLE=0, ST_PRE=1, ST_TX=2, ST_WAIT=3, ST_CAP=4, ST_GAP=5, ST_ACK=6, ST_POST=7;
    reg [2:0] st = ST_IDLE;
    reg [4:0] bit_clk = 0;
    reg [7:0] idx = 0;
    reg [15:0] timer = 0, turnaround_clk = 0, active_clk = 0, post_idle_clk = 0;
    reg [7:0] cap_cells = 0, glitch_cnt = 0, align_err = 0, seq = 0;
    reg [1:0] first_cell = 0;
    reg saw_resp = 0, resp_ovf = 0, oe_err = 0;
    reg p2_seen = 0, p3_seen = 0, p4_seen = 0, p6_seen = 0;
    reg [239:0] cap_data = 0;
    wire busy = (st != ST_IDLE);

    wire [335:0] capture_word = {
        16'h5542,
        {busy, saw_resp, resp_ovf, oe_err, p6_seen, p3_seen, p4_seen, p2_seen},
        turnaround_clk,
        active_clk,
        cap_cells,
        glitch_cnt,
        align_err,
        seq,
        8'd0,
        cap_data
    };

    always @(posedge clk) begin
        prev_sck <= sck_s[1];
        prev_csn <= csn_s[1];
        start_pulse <= 1'b0;

        if (!arm_s[1]) begin
            spi_bits <= 0;
            cmd_sr <= 0;
        end else if (sel_s[1]) begin
            if (prev_csn && !csn_s[1]) begin
                ro_sr <= capture_word;
                spi_bits <= 0;
                cmd_sr <= 0;
            end else if (!csn_s[1]) begin
                if (!prev_sck && sck_s[1]) begin
                    cmd_sr <= {cmd_sr[254:0], mosi_s[1]};
                    if (!(&spi_bits)) spi_bits <= spi_bits + 1'b1;
                end else if (prev_sck && !sck_s[1]) begin
                    ro_sr <= {ro_sr[334:0], 1'b0};
                end
            end else if (!prev_csn && csn_s[1]) begin
                if (spi_bits == 10'd256 && cmd_sr[255:248] == 8'hA5 && !busy) begin
                    cmd_tx_len    <= cmd_sr[247:240];
                    cmd_ack_len   <= cmd_sr[239:232];
                    cmd_flags     <= cmd_sr[231:224];
                    cmd_tx_cells  <= cmd_sr[223:104];
                    cmd_ack_cells <= cmd_sr[103:40];
                    start_pulse   <= 1'b1;
                end
            end
        end

        if (!live) begin
            st <= ST_IDLE;
            host_bus <= 2'b01;
            bit_clk <= 0; idx <= 0; timer <= 0;
            turnaround_clk <= 0; active_clk <= 0; post_idle_clk <= 0;
            cap_cells <= 0; glitch_cnt <= 0; align_err <= 0; seq <= 0;
            saw_resp <= 0; resp_ovf <= 0; oe_err <= 0;
            p2_seen <= 0; p3_seen <= 0; p4_seen <= 0; p6_seen <= 0;
            cap_data <= 0;
        end else begin
            // Observe coordination pads whenever live during a transaction.
            if (busy) begin
                if (local_pads[2]) p2_seen <= 1'b1;
                if (local_pads[3]) p3_seen <= 1'b1;
                if (local_pads[4]) p4_seen <= 1'b1;
                if (local_pads[6]) p6_seen <= 1'b1;
            end
            case (st)
                ST_IDLE: begin
                    host_bus <= 2'b01;
                    if (start_pulse) begin
                        st <= ST_PRE;
                        timer <= 16'd1200; // 50 cells idle J (>900 clk)
                        bit_clk <= 0; idx <= 0;
                        turnaround_clk <= 0; active_clk <= 0; post_idle_clk <= 0;
                        cap_cells <= 0; glitch_cnt <= 0; align_err <= 0;
                        saw_resp <= 0; resp_ovf <= 0; oe_err <= 0;
                        p2_seen <= 0; p3_seen <= 0; p4_seen <= 0; p6_seen <= 0;
                        cap_data <= 0;
                    end
                end
                ST_PRE: begin
                    host_bus <= 2'b01;
                    if (timer == 0) begin
                        st <= ST_TX;
                        idx <= 0; bit_clk <= 0;
                        host_bus <= cmd_tx_cells[119:118];
                    end else timer <= timer - 1'b1;
                end
                ST_TX: begin
                    if (bit_clk == 5'd23) begin
                        bit_clk <= 0;
                        if (idx + 1 >= cmd_tx_len) begin
                            host_bus <= 2'b01;
                            st <= ST_WAIT;
                            timer <= 0;
                        end else begin
                            idx <= idx + 1'b1;
                            host_bus <= cmd_tx_cells[119 - 2*(idx+1) -: 2];
                        end
                    end else bit_clk <= bit_clk + 1'b1;
                end
                ST_WAIT: begin
                    host_bus <= 2'b01;
                    timer <= timer + 1'b1;
                    if (dev_tx) begin
                        saw_resp <= 1'b1;
                        // turnaround measured from SE0->J (end of last EOP cell = 24 clocks ago)
                        turnaround_clk <= timer + 16'd24;
                        active_clk <= 16'd1;
                        if (oe[1:0] != 2'b11) oe_err <= 1'b1;
                        first_cell <= bus_line;
                        bit_clk <= 5'd1;
                        cap_cells <= 0;
                        st <= ST_CAP;
                    end else if (timer >= 16'd1200) begin
                        // Silent negative case complete.
                        post_idle_clk <= timer;
                        seq <= seq + 1'b1;
                        st <= ST_IDLE;
                    end
                end
                ST_CAP: begin
                    host_bus <= 2'b01;
                    if (!dev_tx) begin
                        // Device released bus cleanly. Wait 2*24=48 clocks before optional ACK.
                        if (bit_clk != 0) align_err <= align_err + 1'b1;
                        timer <= 16'd47;
                        st <= (cmd_ack_len != 0 && cmd_flags[0]) ? ST_GAP : ST_POST;
                    end else begin
                        active_clk <= active_clk + 1'b1;
                        if (oe[1:0] != 2'b11) oe_err <= 1'b1;
                        if (bit_clk == 0) first_cell <= bus_line;
                        else if (bus_line != first_cell) begin
                            if (glitch_cnt != 8'hff) glitch_cnt <= glitch_cnt + 1'b1;
                        end
                        if (bit_clk == 5'd23) begin
                            bit_clk <= 0;
                            if (cap_cells < 8'd120) begin
                                cap_data <= {cap_data[237:0], bus_line};
                                cap_cells <= cap_cells + 1'b1;
                            end else resp_ovf <= 1'b1;
                        end else bit_clk <= bit_clk + 1'b1;
                        if (active_clk >= 16'd4000) begin
                            resp_ovf <= 1'b1;
                            timer <= 16'd47;
                            st <= ST_POST;
                        end
                    end
                end
                ST_GAP: begin
                    host_bus <= 2'b01;
                    if (timer == 0) begin
                        st <= ST_ACK;
                        idx <= 0; bit_clk <= 0;
                        host_bus <= cmd_ack_cells[63:62];
                    end else timer <= timer - 1'b1;
                end
                ST_ACK: begin
                    if (bit_clk == 5'd23) begin
                        bit_clk <= 0;
                        if (idx + 1 >= cmd_ack_len) begin
                            host_bus <= 2'b01;
                            timer <= 16'd1200;
                            st <= ST_POST;
                        end else begin
                            idx <= idx + 1'b1;
                            host_bus <= cmd_ack_cells[63 - 2*(idx+1) -: 2];
                        end
                    end else bit_clk <= bit_clk + 1'b1;
                end
                ST_POST: begin
                    host_bus <= 2'b01;
                    if (timer == 0) begin
                        post_idle_clk <= 16'd1200;
                        seq <= seq + 1'b1;
                        st <= ST_IDLE;
                    end else timer <= timer - 1'b1;
                end
            endcase
        end
    end

    assign miso = (!live || cs_n) ? 1'bz : (sel ? ro_sr[335] : out[0]);
    assign led  = {out[1], saw_resp, live, locked};
endmodule
