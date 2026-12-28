`timescale 1ns/1ps
`default_nettype none
module tb;
    reg clk100=0, arm=0, sel=0, cs_n=1, sclk=0, mosi=0;
    wire miso;
    wire [3:0] led;
    omega_arty_usb_peer dut(clk100, arm, sel, cs_n, sclk, mosi, miso, led);
    always #5 clk100 = ~clk100;

    reg [47:0] img [0:1023];
    reg [255:0] cmds [0:7];
    reg [335:0] cap;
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

    task send_cmd(input [255:0] c);
        begin
            sel = 1; #200; cs_n = 0; #200;
            for (b=255; b>=0; b=b-1) begin
                mosi = c[b]; #200; sclk = 1; #200; sclk = 0;
            end
            #200; cs_n = 1; #200; sel = 0; #200;
        end
    endtask

    task read_cap;
        begin
            sel = 1; #200; cs_n = 0; #200; mosi = 0; cap = 0;
            for (b=335; b>=0; b=b-1) begin
                #200; sclk = 1; cap = {cap[334:0], miso}; #200; sclk = 0;
            end
            #200; cs_n = 1; #200; sel = 0; #200;
        end
    endtask

    initial begin
        for (i=0; i<1024; i=i+1) img[i] = 48'hx;
        $readmemh("usb_sim.hex", img);
        $readmemh("usb_sim_cmds.hex", cmds);
        nf = 0; while (nf < 1024 && img[nf] !== 48'hx) nf = nf + 1;
        $display("USB loading %0d frames", nf);
        #2000; arm = 1; #2000;
        for (i=0; i<nf; i=i+1) send48(img[i]);
        #50000;
        for (i=0; i<6; i=i+1) begin
            send_cmd(cmds[i]);
            #350000;
            read_cap;
            $display("CMD %0d magic=%04x flags=%02x turn=%0d act=%0d cells=%0d gl=%0d al=%0d seq=%0d data=%060x",
                i, cap[335:320], cap[319:312], cap[311:296], cap[295:280],
                cap[279:272], cap[271:264], cap[263:256], cap[255:248], cap[239:0]);
            if (cap[335:320] !== 16'h5542) $finish(1);
        end
        $display("PASS arty_usb_peer_tb");
        $finish(0);
    end
endmodule
