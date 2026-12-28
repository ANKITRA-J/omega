// SPDX-License-Identifier: Apache-2.0
`default_nettype none
// Arty A7-35T wrapper for the 4-engine concurrent UART->I2C + SPI target +
// P7 fault-veto demo on pi3 (exact same JA/A9 pinout as fpga/arty_link.xdc).
//
// While arm=1: JA1-4 talks directly to the unmodified Omega core (0x4f4d).
//   An independent on-FPGA peer runs:
//   - I2C target (0x52, pull-ups on P5/P6, ACKs bytes 1 & 2, 230-clk stretch)
//   - SPI controller on P0..P3 (sends C3, 25, 19; expects MISO A5 C3 25)
//   - Pad monitor on P7 (checks forbidden drive=1&&oe=1 never appears) & IRQ
// While arm=0: Omega is held in reset and shifting JA1-4 (cs_n=0) reads back
//   the frozen 128-bit peer capture register (prefix 0x5654 "VT").
// Note: JD1-4 remain unused/Hi-Z (no external load required on pi3).
module omega_arty_veto(
    input wire clk100, arm, inject, uart_rx,
    input wire cs_n, sclk, mosi, output wire miso,
    inout wire [3:0] jd, output wire [3:0] led);

    wire clk, locked;
    arty_clock #(.MULT(9), .DIVIDE(15)) clocks(clk100, clk, locked);

    (* ASYNC_REG="TRUE" *) reg [1:0] enable_sync = 0, trig_sync = 0;
    (* ASYNC_REG="TRUE" *) reg [1:0] rx_sync = 2'b11, csn_sync = 2'b11, sck_sync = 0;
    always @(posedge clk) begin
        enable_sync <= {enable_sync[0], locked && arm};
        trig_sync   <= {trig_sync[0], inject};
        rx_sync     <= {rx_sync[0], uart_rx};
        csn_sync    <= {csn_sync[0], cs_n};
        sck_sync    <= {sck_sync[0], sclk};
    end

    reg [4:0] startup = 0;
    reg prev_arm = 0;
    always @(posedge clk) begin
        prev_arm <= enable_sync[1];
        if (!enable_sync[1]) startup <= 0;
        else if (!(&startup)) startup <= startup + 1'b1;
    end
    wire live = locked && enable_sync[1] && (&startup);
    wire arm_rise = enable_sync[1] && !prev_arm;

    // JD stays safely Hi-Z in this wrapper (unconnected on ps1 pi3).
    assign jd = 4'bzzzz;

    // --- Independent peer signals driving Omega P0..P7 ---
    wire [7:0] out, drive, oe;
    reg spi_mosi = 0, spi_sck = 0, spi_csn = 1;
    reg i2c_ack_low = 0, i2c_stretch_low = 0;

    // Real open-drain resolution on P5 (SDA) and P6 (SCL) with pull-up = 1.
    wire p5_level = (live && oe[5] && !drive[5]) ? 1'b0 :
                    (live && oe[5] &&  drive[5]) ? 1'b1 :
                    i2c_ack_low                  ? 1'b0 : 1'b1;
    wire p6_level = (live && oe[6] && !drive[6]) ? 1'b0 :
                    (live && oe[6] &&  drive[6]) ? 1'b1 :
                    i2c_stretch_low              ? 1'b0 : 1'b1;
    wire p2_level = (live && oe[2]) ? drive[2] : 1'b1;
    wire p7_level = (live && oe[7]) ? drive[7] : 1'b1;

    wire [7:0] inputs = {
        p7_level,
        p6_level,
        p5_level,
        rx_sync[1],
        spi_csn,
        p2_level,
        spi_sck,
        spi_mosi
    };
    wire [7:0] host = {5'b0, mosi, sclk, cs_n};

    tt_um_ankitraj_interval core(host, out, inputs, drive, oe, 1'b1, clk, &startup);

    // --- Independent I2C target peer + SPI controller peer + guard monitor ---
    reg prev_p5 = 1, prev_p6 = 1, prev_rx = 1;
    reg i2c_active = 0, i2c_done = 0, stretch_seen = 0;
    reg [7:0] i2c_clks = 0;
    reg [7:0] stretch_cnt = 0;
    reg [7:0] i2c_addr = 0, i2c_data = 0;
    reg [1:0] i2c_acks = 0;
    reg [3:0] i2c_stops = 0;
    reg [15:0] run_cycles = 0, scl_prev_rise = 0, max_scl_gap = 0;

    reg spi_busy = 0, spi_done = 0, spi_oe_all_ok = 1;
    reg [23:0] spi_reply = 0;
    reg [1:0] spi_byte_idx = 0;
    reg [2:0] spi_bit_idx = 0;
    reg [2:0] spi_phase = 0; // 0=idle/wait, 1=cs_low_pre, 2=clk_low, 3=clk_high, 4=cs_hold, 5=cs_gap
    reg [7:0] spi_timer = 0;
    reg [23:0] spi_tx_shift = 24'hC32519;

    reg uart_seen = 0;
    reg p7_low_seen = 0, p7_forbidden_seen = 0;
    reg irq_seen = 0, irq_during_i2c = 0, irq_during_spi = 0;
    reg [15:0] irq_cycle = 0;

    wire [7:0] cur_spi_byte = (spi_byte_idx == 0) ? 8'hC3 :
                              (spi_byte_idx == 1) ? 8'h25 : 8'h19;
    wire cur_spi_bit = cur_spi_byte[7 - spi_bit_idx];

    always @(posedge clk) begin
        if (!locked) begin
            prev_p5 <= 1; prev_p6 <= 1; prev_rx <= 1;
            i2c_active <= 0; i2c_done <= 0; stretch_seen <= 0;
            i2c_clks <= 0; stretch_cnt <= 0; i2c_addr <= 0; i2c_data <= 0;
            i2c_acks <= 0; i2c_stops <= 0; run_cycles <= 0;
            scl_prev_rise <= 0; max_scl_gap <= 0;
            i2c_ack_low <= 0; i2c_stretch_low <= 0;
            spi_busy <= 0; spi_done <= 0; spi_oe_all_ok <= 1; spi_reply <= 0;
            spi_byte_idx <= 0; spi_bit_idx <= 0; spi_phase <= 0; spi_timer <= 0;
            spi_mosi <= 0; spi_sck <= 0; spi_csn <= 1;
            uart_seen <= 0; p7_low_seen <= 0; p7_forbidden_seen <= 0;
            irq_seen <= 0; irq_during_i2c <= 0; irq_during_spi <= 0; irq_cycle <= 0;
        end else if (arm_rise) begin
            // Clear peer capture only at start of a new armed run.
            prev_p5 <= 1; prev_p6 <= 1; prev_rx <= 1;
            i2c_active <= 0; i2c_done <= 0; stretch_seen <= 0;
            i2c_clks <= 0; stretch_cnt <= 0; i2c_addr <= 0; i2c_data <= 0;
            i2c_acks <= 0; i2c_stops <= 0; run_cycles <= 0;
            scl_prev_rise <= 0; max_scl_gap <= 0;
            i2c_ack_low <= 0; i2c_stretch_low <= 0;
            spi_busy <= 0; spi_done <= 0; spi_oe_all_ok <= 1; spi_reply <= 0;
            spi_byte_idx <= 0; spi_bit_idx <= 0; spi_phase <= 0; spi_timer <= 0;
            spi_mosi <= 0; spi_sck <= 0; spi_csn <= 1;
            uart_seen <= 0; p7_low_seen <= 0; p7_forbidden_seen <= 0;
            irq_seen <= 0; irq_during_i2c <= 0; irq_during_spi <= 0; irq_cycle <= 0;
        end else if (live) begin
            prev_p5 <= p5_level;
            prev_p6 <= p6_level;
            prev_rx <= rx_sync[1];

            if (prev_rx && !rx_sync[1]) uart_seen <= 1'b1;

            // P7 pad monitor & IRQ capture (never drives P7).
            if (oe[7] && !drive[7]) p7_low_seen <= 1'b1;
            if (oe[7] &&  drive[7]) p7_forbidden_seen <= 1'b1;
            if (!irq_seen && out[1]) begin
                irq_seen       <= 1'b1;
                irq_during_i2c <= i2c_active;
                irq_during_spi <= !spi_csn;
                irq_cycle      <= run_cycles;
            end

            // I2C cycle counter & clock-stretch drive.
            if (i2c_active && !(&run_cycles)) run_cycles <= run_cycles + 1'b1;
            if (stretch_cnt != 0) begin
                i2c_stretch_low <= 1'b1;
                stretch_seen    <= 1'b1;
                stretch_cnt     <= stretch_cnt - 1'b1;
            end else begin
                i2c_stretch_low <= 1'b0;
            end

            // START / STOP detection.
            if (!i2c_active && prev_p5 && !p5_level && p6_level) begin
                i2c_active    <= 1'b1;
                run_cycles    <= 0;
                scl_prev_rise <= 0;
                i2c_clks      <= 0;
                // Kick off the independent SPI controller right at I2C START.
                if (!spi_busy && !spi_done) begin
                    spi_busy     <= 1'b1;
                    spi_phase    <= 3'd2;
                    spi_csn      <= 1'b0;
                    spi_sck      <= 1'b0;
                    spi_byte_idx <= 0;
                    spi_bit_idx  <= 0;
                    spi_timer    <= 8'd23;
                    spi_mosi     <= 1'b1; // MSB of 0xC3
                end
            end else if (i2c_active && !prev_p5 && p5_level && prev_p6 && p6_level) begin
                i2c_active  <= 1'b0;
                i2c_done    <= 1'b1;
                i2c_ack_low <= 1'b0;
                i2c_stops   <= i2c_stops + 1'b1;
            end

            // SCL falling edge: update ACK low (after clock 8 & 17 -> clocks 9 & 18) and stretch on clock 4.
            if (i2c_active && prev_p6 && !p6_level) begin
                i2c_clks <= i2c_clks + 1'b1;
                if (i2c_clks == 8'd8 || i2c_clks == 8'd17)
                    i2c_ack_low <= 1'b1;
                else
                    i2c_ack_low <= 1'b0;
                if (i2c_clks == 8'd3)
                    stretch_cnt <= 8'd230;
            end

            // SCL rising edge: sample SDA data/ACK and track max SCL rise-to-rise gap.
            if (i2c_active && !prev_p6 && p6_level) begin
                if (i2c_clks >= 8'd1 && i2c_clks <= 8'd8)
                    i2c_addr <= {i2c_addr[6:0], p5_level};
                else if (i2c_clks == 8'd9)
                    i2c_acks[0] <= p5_level;
                else if (i2c_clks >= 8'd10 && i2c_clks <= 8'd17)
                    i2c_data <= {i2c_data[6:0], p5_level};
                else if (i2c_clks == 8'd18)
                    i2c_acks[1] <= p5_level;

                if (scl_prev_rise != 0 && (run_cycles - scl_prev_rise) > max_scl_gap)
                    max_scl_gap <= run_cycles - scl_prev_rise;
                scl_prev_rise <= run_cycles;
            end

            // Independent SPI controller state machine (Mode 0, 48 clk/bit, 3 bytes: C3 25 19).
            if (spi_busy) begin
                if (spi_timer != 0) begin
                    spi_timer <= spi_timer - 1'b1;
                end else case (spi_phase)
                    3'd2: begin
                        // End of SCK low phase: sample MISO & check OE, then raise SCK.
                        spi_reply     <= {spi_reply[22:0], p2_level};
                        spi_oe_all_ok <= spi_oe_all_ok && oe[2];
                        spi_sck       <= 1'b1;
                        spi_timer     <= 8'd23;
                        spi_phase     <= 3'd3;
                    end
                    3'd3: begin
                        // End of SCK high phase: lower SCK, advance bit or byte.
                        spi_sck <= 1'b0;
                        if (spi_bit_idx == 3'd7) begin
                            spi_timer <= 8'd15;
                            spi_phase <= 3'd4;
                        end else begin
                            spi_bit_idx <= spi_bit_idx + 1'b1;
                            spi_mosi    <= cur_spi_byte[6 - spi_bit_idx];
                            spi_timer   <= 8'd23;
                            spi_phase   <= 3'd2;
                        end
                    end
                    3'd4: begin
                        // CS hold done: raise CS_n.
                        spi_csn   <= 1'b1;
                        spi_mosi  <= 1'b0;
                        spi_timer <= 8'd89;
                        spi_phase <= 3'd5;
                    end
                    3'd5: begin
                        if (spi_byte_idx == 2'd2) begin
                            spi_busy  <= 1'b0;
                            spi_done  <= 1'b1;
                            spi_phase <= 3'd0;
                        end else begin
                            spi_byte_idx <= spi_byte_idx + 1'b1;
                            spi_bit_idx  <= 3'd0;
                            spi_csn      <= 1'b0;
                            spi_mosi     <= (spi_byte_idx == 2'd0) ? 1'b0 : 1'b0; // MSB of 0x25=0, 0x19=0
                            spi_timer    <= 8'd23;
                            spi_phase    <= 3'd2;
                        end
                    end
                    default: spi_phase <= 3'd0;
                endcase
            end
        end else begin
            // Not armed: keep peer drivers idle while retaining captured result.
            spi_csn <= 1'b1; spi_sck <= 1'b0; spi_mosi <= 1'b0;
            i2c_ack_low <= 1'b0; i2c_stretch_low <= 1'b0;
        end
    end

    // --- Readout shift register (128 bits, active only when arm=0 & cs_n=0) ---
    wire [127:0] capture_word = {
        16'h5654, // "VT"
        spi_reply,
        i2c_addr,
        i2c_data,
        {i2c_done, spi_done, p7_low_seen, p7_forbidden_seen,
         stretch_seen, irq_seen, irq_during_i2c, irq_during_spi},
        irq_cycle,
        {i2c_stops, i2c_acks, spi_oe_all_ok, uart_seen},
        i2c_clks,
        max_scl_gap,
        {13'd0, trig_sync[1], i2c_active, spi_busy}
    };

    // Clean SPI mode-0 shifter synchronized to clk (sclk is <= 1 MHz vs 25 MHz clk).
    reg [127:0] ro_shift = 0;
    reg prev_sck_ro = 0, prev_csn_ro = 1;
    always @(posedge clk) begin
        prev_sck_ro <= sck_sync[1];
        prev_csn_ro <= csn_sync[1];
        if (!enable_sync[1]) begin
            if (prev_csn_ro && !csn_sync[1])
                ro_shift <= capture_word;
            else if (!csn_sync[1] && prev_sck_ro && !sck_sync[1])
                ro_shift <= {ro_shift[126:0], 1'b0};
        end
    end

    wire veto_miso = ro_shift[127];
    assign miso = (!cs_n && live) ? out[0] :
                  (!cs_n && locked && !arm) ? veto_miso :
                  1'bz;
    assign led = {out[1], trig_sync[1], live, locked};
endmodule
