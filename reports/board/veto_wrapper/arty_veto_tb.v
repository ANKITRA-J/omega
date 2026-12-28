`timescale 1ns/1ps
module PLLE2_BASE #(
    parameter CLKFBOUT_MULT = 10,
    parameter CLKOUT0_DIVIDE = 40,
    parameter real CLKIN1_PERIOD = 10.0,
    parameter BANDWIDTH = "OPTIMIZED",
    parameter real CLKFBOUT_PHASE = 0.0,
    parameter real CLKOUT0_DUTY_CYCLE = 0.5,
    parameter real CLKOUT0_PHASE = 0.0,
    parameter DIVCLK_DIVIDE = 1,
    parameter real REF_JITTER1 = 0.0,
    parameter STARTUP_WAIT = "FALSE"
)(
    output wire CLKOUT0, CLKOUT1, CLKOUT2, CLKOUT3, CLKOUT4, CLKOUT5, CLKFBOUT,
    output reg LOCKED = 0,
    input wire CLKIN1, CLKFBIN, PWRDWN, RST
);
    reg clk25 = 0;
    integer div = 0;
    integer lock_cnt = 0;
    always @(posedge CLKIN1) begin
        if (RST) begin div <= 0; clk25 <= 0; lock_cnt <= 0; LOCKED <= 0; end
        else begin
            if (div == 1) begin div <= 0; clk25 <= ~clk25; end
            else div <= div + 1;
            if (lock_cnt < 20) lock_cnt <= lock_cnt + 1;
            else LOCKED <= 1'b1;
        end
    end
    assign CLKOUT0 = clk25;
    assign CLKFBOUT = clk25;
    assign CLKOUT1 = 0; assign CLKOUT2 = 0; assign CLKOUT3 = 0; assign CLKOUT4 = 0; assign CLKOUT5 = 0;
endmodule

module BUFG(output wire O, input wire I);
    assign O = I;
endmodule

module arty_veto_tb;
    reg clk100 = 0;
    always #5 clk100 = ~clk100; // 100 MHz

    reg arm = 0, inject = 0, uart_rx = 1, cs_n = 1, sclk = 0, mosi = 0;
    wire miso;
    wire [3:0] jd, led;

    omega_arty_veto dut(clk100, arm, inject, uart_rx, cs_n, sclk, mosi, miso, jd, led);

    reg [47:0] clean_mem [0:91];
    reg [47:0] fault_mem [0:91];
    initial begin
        $readmemh("/Users/aayush/.gemini/antigravity/brain/d6db3dd7-ebdf-47f0-84ce-da120de44b78/scratch/arty_veto/veto_clean.hex", clean_mem);
        $readmemh("/Users/aayush/.gemini/antigravity/brain/d6db3dd7-ebdf-47f0-84ce-da120de44b78/scratch/arty_veto/veto_fault.hex", fault_mem);
    end

    task automatic spi_xfer48(input [47:0] tx, output [47:0] rx);
        integer i;
        begin
            rx = 0;
            cs_n = 0; #200;
            for (i = 47; i >= 0; i = i - 1) begin
                mosi = tx[i]; #200;
                sclk = 1; #200;
                rx = {rx[46:0], miso};
                sclk = 0; #200;
            end
            cs_n = 1; #400;
        end
    endtask

    task automatic spi_read128(output [127:0] rx);
        integer i;
        begin
            rx = 0;
            cs_n = 0; #1000;
            for (i = 127; i >= 0; i = i - 1) begin
                mosi = 0; #200;
                sclk = 1; #200;
                rx = {rx[126:0], miso};
                sclk = 0; #200;
            end
            cs_n = 1; #400;
        end
    endtask

    task automatic uart_byte(input [7:0] b);
        integer i;
        begin
            // 115,200 baud ~ 8680 ns/bit (217 clk @ 25 MHz)
            uart_rx = 0; #8680;
            for (i = 0; i < 8; i = i + 1) begin
                uart_rx = b[i]; #8680;
            end
            uart_rx = 1; #8680;
        end
    endtask

    task automatic run_case(input [31:0] label, input fault, input [7:0] data);
        integer k;
        reg [47:0] rx48, st, tr_ptr, tr;
        reg [127:0] cap;
        reg [15:0] magic, irq_cyc, max_gap;
        reg [23:0] spi_rep;
        reg [7:0] i2c_a, i2c_d, flags, misc, clks;
        begin
            arm = 0; inject = fault; #2000;
            arm = 1; #4000;
            // Load 92 frames
            for (k = 0; k < 92; k = k + 1) begin
                spi_xfer48(fault ? fault_mem[k] : clean_mem[k], rx48);
                if (rx48[47:32] !== 16'h4f4d) begin
                    $display("FAIL %s bad header %012x at frame %0d", label, rx48, k);
                    $fatal(1);
                end
            end
            // Send 0x55 training + payload byte on UART
            uart_byte(8'h55);
            uart_byte(data);
            // Wait long enough for I2C (2 bytes + 230-clk stretch + STOP) & 3 SPI bytes
            #400000;
            // Read Omega own status & latest trace
            spi_xfer48(48'h600000000000, rx48); // read lane 0 idx 0
            spi_xfer48(48'h000000000000, st);
            spi_xfer48(48'h600005000000, rx48); // read trace ptr idx 5
            spi_xfer48(48'h000000000000, tr_ptr);
            // Disarm and read independent peer capture (128 bits)
            arm = 0; #2000;
            spi_read128(cap);
            magic   = cap[127:112];
            spi_rep = cap[111:88];
            i2c_a   = cap[87:80];
            i2c_d   = cap[79:72];
            flags   = cap[71:64];
            irq_cyc = cap[63:48];
            misc    = cap[47:40];
            clks    = cap[39:32];
            max_gap = cap[31:16];
            $display("CASE %s fault=%0d data=%02x omega_st=%08x cap_magic=%04x spi=%06x i2c=%02x:%02x flags=%02x misc=%02x clks=%0d irq_cyc=%0d max_gap=%0d",
                     label, fault, data, st[31:0], magic, spi_rep, i2c_a, i2c_d, flags, misc, clks, irq_cyc, max_gap);
            if (magic !== 16'h5654) $fatal(1, "bad magic");
            if (spi_rep !== 24'ha5c325) $fatal(1, "bad spi reply");
            if (i2c_a !== 8'ha4 || i2c_d !== data) $fatal(1, "bad i2c bytes");
            if (flags[7] !== 1'b1 || flags[6] !== 1'b1) $fatal(1, "i2c/spi not done");
            if (flags[5] !== 1'b1 || flags[4] !== 1'b0) $fatal(1, "p7 monitor failed");
            if (flags[3] !== 1'b1) $fatal(1, "stretch missing");
            if (flags[2] !== fault) $fatal(1, "irq mismatch");
            if (fault && (flags[1] !== 1'b1 || flags[0] !== 1'b1)) $fatal(1, "irq not concurrent");
            if (misc[7:4] !== 4'd1 || misc[3:2] !== 2'b00 || misc[1] !== 1'b1) $fatal(1, "stop/ack/oe bad");
            if (max_gap < 16'd290) $fatal(1, "stretch gap too short");
            if ((st[31:0] & 32'hffffff7f) !== (fault ? 32'h20000055 : 32'h00000015)) $fatal(1, "bad omega status");
        end
    endtask

    initial begin
        #500;
        run_case("CLN1", 1'b0, 8'hC7);
        run_case("VETO", 1'b1, 8'h39);
        run_case("REC2", 1'b0, 8'hA5);
        $display("PASS arty_veto_tb: clean, concurrent veto, and recovery all verified");
        $finish;
    end
endmodule
