// SPDX-License-Identifier: Apache-2.0
`default_nettype none
// Arty A7-35T wrapper (36 MHz fabric clock, 25 MHz MII ref clock) connecting
// the unmodified frozen Omega core (554737d) to the onboard 10/100 Ethernet PHY
// (TI DP83848J / IEEE 802.3 MII) over the physical RJ45 port.
//
// Zero ARP, MAC, IP, EtherType, or CRC logic exists in this wrapper.
// It only performs:
//   1. MDIO setup (advertise 10BASE-T FD/HD so eth_rx_clk/eth_tx_clk = 2.5 MHz,
//      oversampled cleanly in the single 36 MHz domain) and status readout.
//   2. Dumb MII RX (4-bit nibbles, low-nibble first) -> 72-byte buffer ->
//      6 clk/bit ideal Manchester onto Omega P4/P5.
//   3. Dumb capture of Omega P7 (tx_en) + P2^P3 (Manchester) -> 72-byte buffer
//      -> MII TX (4-bit nibbles, low-nibble first) onto eth_txd[3:0]/eth_tx_en.
//
// Host SPI (arm=1):
//   sel=0: direct connection to unmodified Omega (JA1-4, 0x4f4d).
//   sel=1: bridge control/readout (core sees cs_n=1, undisturbed).
//     Commands (first byte on MOSI, latched at CS_N rising):
//       0xB1 + 1 byte flags (bit0=arm_relay, bit1=clear_counts, bit2=skip_pre_pad)
//       0xB2 + 1 byte cfg   (rx_target_len, default 72)
//       0xB3 + 1 byte mdio_addr_override (bit7=1 enables force, bits[4:0]=addr)
//     Readout (shifted out on MISO starting at CS_N falling, 1344 bits = 168 bytes):
//       [16 B header] + [76 B raw RX buffer] + [76 B raw TX buffer]
module omega_arty_eth_arp(
    input  wire       clk100,
    input  wire       arm,
    input  wire       sel,
    input  wire       cs_n,
    input  wire       sclk,
    input  wire       mosi,
    output wire       miso,
    output wire [3:0] led,
    // Arty A7 Ethernet PHY (MII)
    output wire       eth_ref_clk,
    output wire       eth_rstn,
    output wire       eth_mdc,
    inout  wire       eth_mdio,
    input  wire       eth_rx_clk,
    input  wire       eth_rx_dv,
    input  wire [3:0] eth_rxd,
    input  wire       eth_rxerr,
    input  wire       eth_tx_clk,
    output reg        eth_tx_en,
    output reg  [3:0] eth_txd
);
    // 100 MHz * 9 = 900 MHz VCO; /25 = 36 MHz fabric, /36 = 25 MHz PHY ref.
    wire fb, raw36, raw25, clk, locked;
    PLLE2_BASE #(
        .CLKIN1_PERIOD(10.000),
        .DIVCLK_DIVIDE(1),
        .CLKFBOUT_MULT(9),
        .CLKOUT0_DIVIDE(25),
        .CLKOUT1_DIVIDE(36)
    ) pll (
        .CLKIN1(clk100), .CLKFBOUT(fb), .CLKFBIN(fb),
        .CLKOUT0(raw36), .CLKOUT1(raw25),
        .CLKOUT2(), .CLKOUT3(), .CLKOUT4(), .CLKOUT5(),
        .RST(1'b0), .PWRDWN(1'b0), .LOCKED(locked)
    );
    BUFG bufg_clk(.I(raw36), .O(clk));
    BUFG bufg_ref(.I(raw25), .O(eth_ref_clk));

    // Synchronize host pins and PHY MII inputs into the single 36 MHz domain.
    (* ASYNC_REG="TRUE" *) reg [1:0] arm_s=0, sel_s=0, csn_s=3, sck_s=0, mosi_s=0;
    (* ASYNC_REG="TRUE" *) reg [1:0] rxc_s=0, rxdv_s=0, rxer_s=0, txc_s=0, mdio_s=3;
    (* ASYNC_REG="TRUE" *) reg [3:0] rxd_m=0, rxd_s=0;
    reg [4:0] startup = 0;
    reg [3:0] lock_s = 0;
    always @(posedge clk or negedge locked) begin
        if (!locked) lock_s <= 0;
        else lock_s <= {lock_s[2:0], 1'b1};
    end
    wire sys_ok = lock_s[3];

    always @(posedge clk) begin
        arm_s  <= {arm_s[0], sys_ok && arm};
        sel_s  <= {sel_s[0], sel};
        csn_s  <= {csn_s[0], cs_n};
        sck_s  <= {sck_s[0], sclk};
        mosi_s <= {mosi_s[0], mosi};
        rxc_s  <= {rxc_s[0], eth_rx_clk};
        rxdv_s <= {rxdv_s[0], eth_rx_dv};
        rxer_s <= {rxer_s[0], eth_rxerr};
        txc_s  <= {txc_s[0], eth_tx_clk};
        mdio_s <= {mdio_s[0], eth_mdio};
        rxd_m  <= eth_rxd;
        rxd_s  <= rxd_m;
        if (!arm_s[1]) startup <= 0;
        else if (!(&startup)) startup <= startup + 1'b1;
    end
    wire live = sys_ok && arm_s[1] && (&startup);

    // Hold PHY reset low for ~29 ms after PLL lock (stays released across arm toggles).
`ifdef SIM
    localparam integer RST_BITS = 6;
`else
    localparam integer RST_BITS = 20;
`endif
    reg [RST_BITS:0] phy_rst_cnt = 0;
    always @(posedge clk) begin
        if (!sys_ok) phy_rst_cnt <= 0;
        else if (!phy_rst_cnt[RST_BITS]) phy_rst_cnt <= phy_rst_cnt + 1'b1;
    end
    assign eth_rstn = phy_rst_cnt[RST_BITS];

    // -------- MDIO state machine (Clause 22, ~1.125 MHz MDC) --------
    reg mdio_oe = 0, mdio_out = 1, mdc_r = 0;
    assign eth_mdc = mdc_r;
    assign eth_mdio = mdio_oe ? mdio_out : 1'bz;

    reg [4:0]  mdio_div = 0;
    reg [6:0]  mdio_bit = 0;
    reg        mdio_busy = 0, mdio_is_rd = 0;
    reg [63:0] mdio_tx = 0;
    reg [15:0] mdio_rx = 0;
    reg        mdio_done = 0;

    // PHY configuration/polling FSM
    localparam M_WAIT=0, M_ID1=1, M_ID2=2, M_WR_ANAR=3, M_WR_BMCR=4, M_POLL_BMSR=5, M_POLL_LPA=6, M_POLL_STS=7, M_IDLE=8;
    reg [3:0]  m_st = M_WAIT;
    reg [4:0]  phy_addr = 5'd1;
    reg [15:0] phy_id1 = 0, phy_id2 = 0, phy_bmsr = 0, phy_lpa = 0, phy_sts = 0;
    reg        phy_cfg_done = 0;
    reg [19:0] m_wait = 0;
    reg        phy_addr_override = 0;
    reg [4:0]  phy_addr_set = 5'd1;

    task start_mdio;
        input is_rd;
        input [4:0] paddr;
        input [4:0] raddr;
        input [15:0] wdata;
        begin
            // 32-bit preamble (1s) + ST(01) + OP(10 read / 01 write) + PHYAD + REGAD + TA + DATA
            mdio_tx <= {32'hffffffff, 2'b01, is_rd ? 2'b10 : 2'b01, paddr, raddr, 2'b10, wdata};
            mdio_is_rd <= is_rd;
            mdio_bit <= 0;
            mdio_div <= 0;
            mdio_busy <= 1'b1;
            mdio_done <= 1'b0;
            mdc_r <= 1'b0;
        end
    endtask

    always @(posedge clk) begin
        if (!sys_ok || !eth_rstn) begin
            mdio_busy <= 0; mdio_done <= 0; mdio_oe <= 0; mdio_out <= 1; mdc_r <= 0;
            mdio_div <= 0; mdio_bit <= 0; mdio_rx <= 0;
            m_st <= M_WAIT; m_wait <= 0; phy_addr <= 5'd1;
            phy_id1 <= 0; phy_id2 <= 0; phy_bmsr <= 0; phy_lpa <= 0; phy_sts <= 0;
            phy_cfg_done <= 0;
        end else begin
            mdio_done <= 1'b0;
            if (mdio_busy) begin
                mdio_div <= mdio_div + 1'b1;
                if (mdio_div == 5'd15) begin
                    // Falling edge: set up next bit on mdio_out
                    mdc_r <= 1'b0;
                    if (mdio_bit < 7'd64) begin
                        if (mdio_is_rd && mdio_bit >= 7'd46) begin
                            mdio_oe <= 1'b0;
                        end else begin
                            mdio_oe <= 1'b1;
                            mdio_out <= mdio_tx[63 - mdio_bit];
                        end
                    end else begin
                        mdio_oe <= 1'b0;
                        mdio_busy <= 1'b0;
                        mdio_done <= 1'b1;
                    end
                end else if (mdio_div == 5'd31) begin
                    // Rising edge: sample mdio_in during read data phase (bits 48..63)
                    mdc_r <= 1'b1;
                    if (mdio_is_rd && mdio_bit >= 7'd48 && mdio_bit < 7'd64)
                        mdio_rx <= {mdio_rx[14:0], mdio_s[1]};
                    mdio_bit <= mdio_bit + 1'b1;
                end
            end else begin
                case (m_st)
                    M_WAIT: begin
                        m_wait <= m_wait + 1'b1;
`ifdef SIM
                        if (m_wait == 20'd16) begin
`else
                        if (&m_wait) begin
`endif
                            m_wait <= 0;
                            phy_addr <= phy_addr_override ? phy_addr_set : 5'd1;
                            start_mdio(1'b1, phy_addr_override ? phy_addr_set : 5'd1, 5'd2, 16'd0);
                            m_st <= M_ID1;
                        end
                    end
                    M_ID1: if (mdio_done) begin
                        phy_id1 <= mdio_rx;
                        if (!phy_addr_override && (mdio_rx == 16'hffff || mdio_rx == 16'h0000) && phy_addr == 5'd1) begin
                            phy_addr <= 5'd0;
                            start_mdio(1'b1, 5'd0, 5'd2, 16'd0);
                        end else begin
                            start_mdio(1'b1, phy_addr, 5'd3, 16'd0);
                            m_st <= M_ID2;
                        end
                    end
                    M_ID2: if (mdio_done) begin
                        phy_id2 <= mdio_rx;
                        // Advertise 10BASE-T FD (bit6) + 10BASE-T HD (bit5) + IEEE 802.3 (bit0).
                        start_mdio(1'b0, phy_addr, 5'd4, 16'h0061);
                        m_st <= M_WR_ANAR;
                    end
                    M_WR_ANAR: if (mdio_done) begin
                        // Enable Auto-Neg (bit12) + Restart Auto-Neg (bit9).
                        start_mdio(1'b0, phy_addr, 5'd0, 16'h1200);
                        m_st <= M_WR_BMCR;
                    end
                    M_WR_BMCR: if (mdio_done) begin
                        phy_cfg_done <= 1'b1;
                        m_st <= M_IDLE;
                        m_wait <= 0;
                    end
                    M_IDLE: begin
                        m_wait <= m_wait + 1'b1;
`ifdef SIM
                        if (m_wait == 20'd32) begin
`else
                        if (m_wait == 20'd200000) begin
`endif
                            m_wait <= 0;
                            start_mdio(1'b1, phy_addr, 5'd1, 16'd0);
                            m_st <= M_POLL_BMSR;
                        end
                    end
                    M_POLL_BMSR: if (mdio_done) begin
                        phy_bmsr <= mdio_rx;
                        start_mdio(1'b1, phy_addr, 5'd5, 16'd0);
                        m_st <= M_POLL_LPA;
                    end
                    M_POLL_LPA: if (mdio_done) begin
                        phy_lpa <= mdio_rx;
                        start_mdio(1'b1, phy_addr, 5'd16, 16'd0);
                        m_st <= M_POLL_STS;
                    end
                    M_POLL_STS: if (mdio_done) begin
                        phy_sts <= mdio_rx;
                        m_st <= M_IDLE;
                        m_wait <= 0;
                    end
                    default: m_st <= M_IDLE;
                endcase
            end
        end
    end

    // -------- Unmodified frozen Omega core --------
    wire [7:0] out, drive, oe;
    wire [7:0] local_pads = drive & oe;
    reg rx_data = 0, rx_valid = 0;
    wire [7:0] inputs = {local_pads[7:6], rx_valid, rx_data, local_pads[3:0]};
    tt_um_ankitraj_interval core(
        {5'b0, mosi, sclk, cs_n || sel}, out, inputs,
        drive, oe, 1'b1, clk, &startup
    );

    // -------- Host bridge SPI (sel=1, core untouched) --------
    reg prev_sck = 0, prev_csn = 1;
    reg [15:0] cmd_sr = 0;
    reg [7:0]  spi_bits = 0;
    reg        relay_armed = 0;
    reg        clear_pulse = 0;
    reg        arm_pulse = 0;
    reg [7:0]  rx_target_len = 8'd72;

    // 76-byte capture buffers (MSB byte = index 0)
    reg [607:0] rx_buf = 0;
    reg [607:0] tx_buf = 0;
    reg [6:0]   rx_len = 0, rx_cur_idx = 0;
    reg         rx_hi_nib = 0, rx_active = 0, rx_sfd = 0, rx_prev_5 = 0, rx_err_lat = 0;
    reg [3:0]   rx_lo_nib = 0;
    reg [7:0]   rx_frames = 0, tx_frames = 0;
    reg         rx_ovf = 0;
    reg         relay_done = 0;

    // Omega feed/capture FSM
    localparam ST_IDLE=0, ST_FEED=1, ST_WAIT=2, ST_CAP=3, ST_MII_TX=4;
    reg [2:0]   st = ST_IDLE;
    reg         rxc_d = 0, txc_d = 0;
    reg [15:0]  feed_cnt = 0, wait_cnt = 0, gap_clk = 0, tx_clk = 0, tx_bits = 0;
    reg [9:0]   feed_bit = 0;
    reg [2:0]   feed_phase = 0, sub = 0;
    reg [5:0]   manch_acc = 0, phase_acc = 0;
    reg         saw_tx = 0, tx_ovf = 0, oe_err = 0, phase_err = 0, manch_err = 0;
    reg         mii_tx_active = 0;
    reg [6:0]   mii_tx_byte = 0;
    reg         mii_tx_hi = 0;

    // Read current bit for Omega P4 from rx_buf[607 - 8*byte -: 8] (byte 0..71, LSB first per byte).
    wire [6:0]  feed_byte_idx = feed_bit[9:3];
    wire [2:0]  feed_bit_in_b = feed_bit[2:0];
    wire [7:0]  feed_byte = (feed_byte_idx < 7'd72) ? rx_buf[607 - 8*feed_byte_idx -: 8] : 8'd0;
    wire        feed_logic_bit = feed_byte[feed_bit_in_b];
    wire        feed_manch = feed_logic_bit ? (feed_phase >= 3'd3) : (feed_phase < 3'd3);

    // Total readout: 16 bytes header + 76 bytes rx_buf + 76 bytes tx_buf = 168 bytes = 1344 bits.
    // Header bytes [0..15]:
    //   0..1: 0x4554 ("ET")
    //   2: flags {relay_armed, relay_done, phy_cfg_done, (st!=ST_IDLE), saw_tx, oe_err, phase_err, manch_err}
    //   3: {rx_ovf, rx_err_lat, tx_ovf, phy_addr}
    //   4..5: phy_bmsr
    //   6..7: phy_sts
    //   8..9: phy_id1
    //   10..11: phy_id2
    //   12: rx_frames
    //   13: tx_frames
    //   14: {1'b0, rx_len}
    //   15: gap_clk[7:0]  (Wait: store full gap/tx_clk/tx_bits? Replace id1/id2 with a mux or expand!)
    // Use 176 bytes = 1408 bits so NOTHING is dropped:
    //   [24 B header] + [76 B rx_buf] + [76 B tx_buf] = 176 B = 1408 bits.
    wire [191:0] hdr = {
        16'h4554,                                                                          // 0..1
        {relay_armed, relay_done, phy_cfg_done, (st!=ST_IDLE), saw_tx, oe_err, phase_err, manch_err}, // 2
        {rx_ovf, rx_err_lat, tx_ovf, phy_addr},                                            // 3
        phy_id1,                                                                           // 4..5
        phy_id2,                                                                           // 6..7
        phy_bmsr,                                                                          // 8..9
        phy_lpa,                                                                           // 10..11
        phy_sts,                                                                           // 12..13
        rx_frames,                                                                         // 14
        tx_frames,                                                                         // 15
        {1'b0, rx_len},                                                                    // 16
        gap_clk[15:8], gap_clk[7:0],                                                       // 17..18
        tx_clk[15:8], tx_clk[7:0],                                                         // 19..20
        tx_bits[15:8], tx_bits[7:0],                                                       // 21..22
        8'hA5                                                                              // 23 (sync marker)
    };
    reg [1407:0] ro_sr = 0;

    // Raw MII RX capture (dumb nibble->byte shift into rx_buf, rising edge of eth_rx_clk).
    // Fires when relay_armed && st==ST_IDLE && !relay_done.
    wire rx_clk_rise = !rxc_d && rxc_s[1];
    wire tx_clk_fall = txc_d && !txc_s[1];
    reg  rx_frame_ready = 0;

    always @(posedge clk) begin
        prev_sck <= sck_s[1];
        prev_csn <= csn_s[1];
        rxc_d <= rxc_s[1];
        txc_d <= txc_s[1];
        clear_pulse <= 1'b0;
        arm_pulse <= 1'b0;
        rx_frame_ready <= 1'b0;

        // Bridge SPI slave (sel=1)
        if (!arm_s[1]) begin
            spi_bits <= 0; cmd_sr <= 0;
        end else if (sel_s[1]) begin
            if (prev_csn && !csn_s[1]) begin
                ro_sr <= {hdr, rx_buf, tx_buf};
                spi_bits <= 0; cmd_sr <= 0;
            end else if (!csn_s[1]) begin
                if (!prev_sck && sck_s[1]) begin
                    cmd_sr <= {cmd_sr[14:0], mosi_s[1]};
                    if (!(&spi_bits)) spi_bits <= spi_bits + 1'b1;
                end else if (prev_sck && !sck_s[1]) begin
                    ro_sr <= {ro_sr[1406:0], 1'b0};
                end
            end else if (!prev_csn && csn_s[1]) begin
                if (spi_bits == 8'd16) begin
                    if (cmd_sr[15:8] == 8'hB1) begin
                        if (cmd_sr[1]) clear_pulse <= 1'b1;
                        if (cmd_sr[0]) arm_pulse <= 1'b1;
                        else relay_armed <= 1'b0;
                    end else if (cmd_sr[15:8] == 8'hB2) begin
                        rx_target_len <= cmd_sr[7:0];
                    end else if (cmd_sr[15:8] == 8'hB3) begin
                        phy_addr_override <= cmd_sr[7];
                        phy_addr_set <= cmd_sr[4:0];
                    end
                end
            end
        end

        if (clear_pulse) begin
            rx_buf <= 0; tx_buf <= 0;
            rx_len <= 0; rx_cur_idx <= 0; rx_hi_nib <= 0; rx_active <= 0; rx_sfd <= 0; rx_prev_5 <= 0;
            rx_err_lat <= 0; rx_ovf <= 0;
            gap_clk <= 0; tx_clk <= 0; tx_bits <= 0;
            saw_tx <= 0; tx_ovf <= 0; oe_err <= 0; phase_err <= 0; manch_err <= 0;
            relay_done <= 1'b0;
            st <= ST_IDLE;
            rx_valid <= 1'b0; rx_data <= 1'b0;
            eth_tx_en <= 1'b0; eth_txd <= 4'd0;
            mii_tx_active <= 1'b0;
        end
        if (arm_pulse) begin
            relay_armed <= 1'b1;
            relay_done <= 1'b0;
            rx_cur_idx <= 0; rx_hi_nib <= 0; rx_active <= 0; rx_sfd <= 0; rx_prev_5 <= 0;
            rx_err_lat <= 0; rx_ovf <= 0;
            gap_clk <= 0; tx_clk <= 0; tx_bits <= 0;
            saw_tx <= 0; tx_ovf <= 0; oe_err <= 0; phase_err <= 0; manch_err <= 0;
        end

        // MII RX capture with standard IEEE 802.3 Clause 22 SFD lock:
        // Wait for 0x5 -> 0xD nibble delimiter (handles PHYs that trim an odd
        // preamble nibble in 10BASE-T), normalize bytes 0..7 to 55..55 D5, and
        // capture raw following bytes verbatim into rx_buf[8..75].
        // Only hand minimum-size 72-byte frames (64 B frame+FCS) to the
        // single-shot 72-byte responder so background DHCP/mDNS frames don't consume the arm.
        if (!sys_ok) begin
            rx_active <= 0; rx_sfd <= 0; rx_prev_5 <= 0; rx_hi_nib <= 0; rx_cur_idx <= 0; rx_len <= 0;
            rx_frames <= 0; rx_err_lat <= 0; rx_ovf <= 0;
        end else if (rx_clk_rise && st == ST_IDLE && relay_armed && !relay_done) begin
            if (rxdv_s[1]) begin
                if (!rx_active) begin
                    rx_active <= 1'b1;
                    rx_sfd <= 1'b0;
                    rx_prev_5 <= (rxd_s == 4'h5);
                    rx_hi_nib <= 1'b0;
                    rx_cur_idx <= 7'd8;
                    rx_err_lat <= rxer_s[1];
                    rx_ovf <= 1'b0;
                    rx_buf <= {64'h55555555555555d5, 544'd0};
                end else if (!rx_sfd) begin
                    if (rxer_s[1]) rx_err_lat <= 1'b1;
                    if (rx_prev_5 && rxd_s == 4'hd) begin
                        rx_sfd <= 1'b1;
                        rx_hi_nib <= 1'b0;
                        rx_cur_idx <= 7'd8;
                    end else begin
                        rx_prev_5 <= (rxd_s == 4'h5);
                    end
                end else begin
                    if (rxer_s[1]) rx_err_lat <= 1'b1;
                    if (!rx_hi_nib) begin
                        rx_lo_nib <= rxd_s;
                        rx_hi_nib <= 1'b1;
                    end else begin
                        if (rx_cur_idx < 7'd76) begin
                            rx_buf[607 - 8*rx_cur_idx -: 8] <= {rxd_s, rx_lo_nib};
                            rx_cur_idx <= rx_cur_idx + 1'b1;
                        end else rx_ovf <= 1'b1;
                        rx_hi_nib <= 1'b0;
                    end
                end
            end else if (rx_active) begin
                rx_active <= 1'b0;
                rx_sfd <= 1'b0;
                rx_len <= rx_cur_idx;
                rx_frames <= rx_frames + 1'b1;
                if (rx_sfd && !rx_ovf && !rx_hi_nib && rx_cur_idx == 7'd72) rx_frame_ready <= 1'b1;
            end
        end

        // Omega relay FSM
        if (!live) begin
            st <= ST_IDLE; rx_data <= 0; rx_valid <= 0;
            eth_tx_en <= 0; eth_txd <= 0; mii_tx_active <= 0;
        end else begin
            case (st)
                ST_IDLE: begin
                    rx_valid <= 0; rx_data <= 0;
                    eth_tx_en <= 0; eth_txd <= 0;
                    if (rx_frame_ready) begin
                        tx_buf <= 0;
                        feed_cnt <= 0; feed_bit <= 0; feed_phase <= 0;
                        wait_cnt <= 0; gap_clk <= 0; tx_clk <= 0; tx_bits <= 0;
                        sub <= 0; manch_acc <= 0; phase_acc <= 0;
                        saw_tx <= 0; tx_ovf <= 0; oe_err <= 0; phase_err <= 0; manch_err <= 0;
                        st <= ST_FEED;
                    end
                end
                ST_FEED: begin
                    if (feed_cnt >= 16'd3456) begin
                        rx_valid <= 0; rx_data <= 0;
                        wait_cnt <= 0;
                        st <= ST_WAIT;
                    end else begin
                        rx_valid <= 1'b1;
                        rx_data  <= feed_manch;
                        feed_cnt <= feed_cnt + 1'b1;
                        if (feed_phase == 3'd5) begin
                            feed_phase <= 3'd0;
                            if (feed_bit < 10'd576) feed_bit <= feed_bit + 1'b1;
                        end else feed_phase <= feed_phase + 1'b1;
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
                        relay_done <= 1'b1;
                        relay_armed <= 1'b0;
                        st <= ST_IDLE;
                    end else wait_cnt <= wait_cnt + 1'b1;
                end
                ST_CAP: begin
                    rx_valid <= 0; rx_data <= 0;
                    if (!local_pads[7]) begin
                        if (sub != 0) manch_err <= 1'b1;
                        if (tx_bits == 16'd576 && !oe_err && !manch_err && !phase_err) begin
                            mii_tx_byte <= 0;
                            mii_tx_hi <= 1'b0;
                            mii_tx_active <= 1'b1;
                            st <= ST_MII_TX;
                        end else begin
                            relay_done <= 1'b1;
                            relay_armed <= 1'b0;
                            st <= ST_IDLE;
                        end
                    end else begin
                        tx_clk <= tx_clk + 1'b1;
                        if (!(oe[7] && oe[3] && oe[2])) oe_err <= 1'b1;
                        if (sub == 3'd5) begin
                            if ({phase_acc[4:0], drive[3]} != 6'b111000) phase_err <= 1'b1;
                            if ({manch_acc[4:0], drive[2] ^ drive[3]} != 6'b111000 &&
                                {manch_acc[4:0], drive[2] ^ drive[3]} != 6'b000111)
                                manch_err <= 1'b1;
                            if (tx_bits < 16'd576) begin
                                // Store raw decoded bit verbatim, LSB-first within each byte
                                tx_buf[607 - 8*tx_bits[9:3] - (7 - tx_bits[2:0])] <=
                                    ({manch_acc[4:0], drive[2] ^ drive[3]} == 6'b000111);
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
                            relay_done <= 1'b1;
                            relay_armed <= 1'b0;
                            st <= ST_IDLE;
                        end
                    end
                end
                ST_MII_TX: begin
                    // Drive raw captured 72-byte frame verbatim onto MII TX on falling edge of eth_tx_clk.
                    if (tx_clk_fall) begin
                        if (mii_tx_byte < 7'd72) begin
                            eth_tx_en <= 1'b1;
                            if (!mii_tx_hi) begin
                                // Low nibble first: bits [3:0]
                                eth_txd <= {tx_buf[607 - 8*mii_tx_byte - 4],
                                            tx_buf[607 - 8*mii_tx_byte - 5],
                                            tx_buf[607 - 8*mii_tx_byte - 6],
                                            tx_buf[607 - 8*mii_tx_byte - 7]};
                                mii_tx_hi <= 1'b1;
                            end else begin
                                // High nibble second: bits [7:4]
                                eth_txd <= {tx_buf[607 - 8*mii_tx_byte - 0],
                                            tx_buf[607 - 8*mii_tx_byte - 1],
                                            tx_buf[607 - 8*mii_tx_byte - 2],
                                            tx_buf[607 - 8*mii_tx_byte - 3]};
                                mii_tx_hi <= 1'b0;
                                mii_tx_byte <= mii_tx_byte + 1'b1;
                            end
                        end else begin
                            eth_tx_en <= 1'b0;
                            eth_txd <= 4'd0;
                            mii_tx_active <= 1'b0;
                            tx_frames <= tx_frames + 1'b1;
                            relay_done <= 1'b1;
                            relay_armed <= 1'b0;
                            st <= ST_IDLE;
                        end
                    end
                end
            endcase
        end
    end

    assign miso = (!live || cs_n) ? 1'bz : (sel ? ro_sr[1407] : out[0]);
    assign led  = {saw_tx, phy_bmsr[2], live, locked};
endmodule
