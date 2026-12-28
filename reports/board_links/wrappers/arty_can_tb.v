`timescale 1ns/1ps
`default_nettype none
// Minimal PLLE2_BASE + BUFG behavioral models for iverilog (100 MHz -> 36 MHz).
module PLLE2_BASE #(parameter CLKIN1_PERIOD=10.0, DIVCLK_DIVIDE=1, CLKFBOUT_MULT=9, CLKOUT0_DIVIDE=25) (
    input wire CLKIN1, CLKFBIN, RST, PWRDWN,
    output wire CLKFBOUT, CLKOUT0, CLKOUT1, CLKOUT2, CLKOUT3, CLKOUT4, CLKOUT5, LOCKED);
    reg out = 0, lock = 0;
    assign CLKFBOUT = CLKIN1;
    assign CLKOUT0 = out;
    assign CLKOUT1 = 0; assign CLKOUT2 = 0; assign CLKOUT3 = 0;
    assign CLKOUT4 = 0; assign CLKOUT5 = 0;
    assign LOCKED = lock;
    initial begin #100; lock = 1; end
    always #(13.888) out = ~out;
endmodule
module BUFG(input wire I, output wire O); assign O = I; endmodule

module tb;
    reg clk100 = 0, arm = 0, sel = 0, cs_n = 1, sclk = 0, mosi = 0;
    wire miso, tx_a, tx_b;
    wire [3:0] led;
    // External wire pull-up modeling JA3 -> BCM9 -> JB3
    wire hat_rx = (miso === 1'b0) ? 1'b0 : 1'b1;
    omega_arty_can dut(clk100, arm, sel, cs_n, sclk, mosi, miso, hat_rx, 1'b1, 1'b1, tx_a, tx_b, led);
    always #5 clk100 = ~clk100;

    reg [47:0] mem [0:511];
    reg [807:0] cap;
    integer i, b, nframes;
    reg [47:0] rx;

    task send48(input [47:0] w);
        begin
            rx = 0;
            cs_n = 0;
            for (b = 47; b >= 0; b = b - 1) begin
                mosi = w[b];
                #200; sclk = 1;
                rx = {rx[46:0], miso};
                #200; sclk = 0;
            end
            #200; cs_n = 1; #200;
            if (rx[47:32] !== 16'h4f4d) begin
                $display("FAIL bad sig %h", rx);
                $finish(1);
            end
        end
    endtask

    task read_cap;
        begin
            sel = 1; #200; cs_n = 0; #200;
            cap = 0;
            for (b = 807; b >= 0; b = b - 1) begin
                #200; sclk = 1;
                cap = {cap[806:0], miso};
                #200; sclk = 0;
            end
            #200; cs_n = 1; #200; sel = 0; #200;
        end
    endtask

    task run_case(input [8*40-1:0] fname, input integer nf, input integer exp_w);
        integer magic, flags, cells, strobes, phase, first, width, last, cycles;
        begin
            for (i = 0; i < 512; i = i + 1) mem[i] = 0;
            $readmemh(fname, mem);
            arm = 0; sel = 0; cs_n = 1; sclk = 0; mosi = 0;
            #2000; arm = 1; #2000;
            for (i = 0; i < nf; i = i + 1) send48(mem[i]);
            // Wait long enough for E2 to run & release P7 (~500 us)
            #600000;
            read_cap;
            magic   = cap[807:792];
            flags   = cap[783:776];
            cells   = cap[775:768];
            strobes = cap[767:760];
            phase   = cap[759:752];
            first   = cap[743:728];
            width   = cap[727:712];
            last    = cap[711:696];
            cycles  = cap[695:680];
            $display("CASE %0s magic=%04x flags=%02x cells=%0d strobes=%0d first=%0d width=%0d last=%0d cycles=%0d",
                     fname, magic, flags, cells, strobes, first, width, last, cycles);
            $display("  sent=%036x", cap[679:536]);
            $display("  reta=%036x", cap[535:392]);
            $display("  ack =%036x", cap[247:104]);
            $display("  dec =%026x", cap[103:0]);
            if (magic !== 16'hca50 || width !== exp_w || (flags & 8'h39) !== 8'h01) begin
                $display("FAIL exp_w=%0d flags=%02x", exp_w, flags);
                $finish(1);
            end
            if (cap[535:392] !== (cap[679:536] & ~cap[247:104])) begin
                $display("FAIL sent != reta");
                $finish(1);
            end
        end
    endtask

    initial begin
        run_case("can_sim_good.hex", 413, 72);
        run_case("can_sim_bad.hex", 413, 0);
        $display("PASS arty_can_tb");
        $finish(0);
    end
endmodule
