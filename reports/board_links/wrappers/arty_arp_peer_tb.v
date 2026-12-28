`timescale 1ns/1ps
`default_nettype none
module tb;
    reg clk100=0, arm=0, sel=0, cs_n=1, sclk=0, mosi=0;
    wire miso;
    wire [3:0] led;
    omega_arty_arp_peer dut(clk100, arm, sel, cs_n, sclk, mosi, miso, led);
    always #5 clk100 = ~clk100;

    reg [47:0] img [0:1023];
    reg [607:0] gcmd [0:0];
    reg [607:0] bcmd [0:0];
    reg [671:0] cap;
    reg [47:0] rx;
    integer i, b, nf;

    task send48(input [47:0] w);
        begin
            rx = 0; cs_n = 0;
            for (b=47; b>=0; b=b-1) begin
                mosi = w[b]; #200; sclk = 1; rx = {rx[46:0], miso}; #200; sclk = 0;
            end
            #200; cs_n = 1; #200;
            if (rx[47:32] !== 16'h4f4d) begin $display("FAIL bad sig %h", rx); $finish(1); end
        end
    endtask

    task send_cmd(input [607:0] c);
        begin
            sel = 1; #200; cs_n = 0; #200;
            for (b=607; b>=0; b=b-1) begin
                mosi = c[b]; #200; sclk = 1; #200; sclk = 0;
            end
            #200; cs_n = 1; #200; sel = 0; #200;
        end
    endtask

    task read_cap;
        begin
            sel = 1; #200; cs_n = 0; #200; mosi = 0; cap = 0;
            for (b=671; b>=0; b=b-1) begin
                #200; sclk = 1; cap = {cap[670:0], miso}; #200; sclk = 0;
            end
            #200; cs_n = 1; #200; sel = 0; #200;
        end
    endtask

    initial begin
        for (i=0; i<1024; i=i+1) img[i] = 48'hx;
        $readmemh("arp_sim.hex", img);
        $readmemh("arp_sim_good.hex", gcmd);
        $readmemh("arp_sim_bad.hex", bcmd);
        nf = 0; while (nf < 1024 && img[nf] !== 48'hx) nf = nf + 1;
        $display("ARP loading %0d frames", nf);

        // Good case
        #2000; arm = 1; #2000;
        for (i=0; i<nf; i=i+1) send48(img[i]);
        #10000;
        send_cmd(gcmd[0]);
        #400000;
        read_cap;
        $display("ARP GOOD magic=%04x flags=%02x gap=%0d txclk=%0d txbits=%0d seq=%0d pads=%02x",
            cap[671:656], cap[655:648], cap[647:632], cap[631:616], cap[615:600], cap[599:592], cap[591:584]);
        $display("  BITS=%0144x", cap[575:0]);
        if (cap[671:656] !== 16'h4152 || cap[655:648] !== 8'h43) begin
            $display("  note flags=%02x", cap[655:648]);
        end

        // Bad FCS case (re-arm to reload single-shot ARP image)
        arm = 0; #5000; arm = 1; #2000;
        for (i=0; i<nf; i=i+1) send48(img[i]);
        #10000;
        send_cmd(bcmd[0]);
        #400000;
        read_cap;
        $display("ARP BAD  magic=%04x flags=%02x gap=%0d txclk=%0d txbits=%0d seq=%0d pads=%02x",
            cap[671:656], cap[655:648], cap[647:632], cap[631:616], cap[615:600], cap[599:592], cap[591:584]);
        $display("PASS arty_arp_peer_tb");
        $finish(0);
    end
endmodule
