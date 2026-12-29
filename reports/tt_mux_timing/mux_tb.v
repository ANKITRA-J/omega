// SPDX-License-Identifier: Apache-2.0
// External mode-0 master. Times in ps. Every trial has the same launch phase.
`timescale 1ps/1ps
`default_nettype none
module mux_tb;
  localparam integer HALF=3*16666, SETUP=2000, HOLD=1000;
  reg clk=0, rst_n=0;
  always #8333 clk=~clk;
  reg [7:0] ui=1;
  wire [7:0] at_core, uo, at_master, drive, enables;
  integer outbound=0, inbound=0;
  assign #(outbound) at_core=ui;
  assign #(inbound) at_master=uo;
  tt_um_ankitraj_interval core(.ui_in(at_core),.uo_out(uo),.uio_in(8'h00),
    .uio_out(drive),.uio_oe(enables),.ena(1'b1),.clk(clk),.rst_n(rst_n));

  time changed=0, edge_time;
  integer min_setup, min_hold, wrong, edges, early_bad;
  reg measuring=0;
  always @(at_master[0]) begin
    changed=$time;
    if (measuring && $time>=edge_time && $time-edge_time<min_hold)
      min_hold=$time-edge_time;
  end

  task automatic transfer(input [47:0] command, input [47:0] expected);
    integer i;
    begin
      for (i=47;i>=0;i=i-1) begin
        ui={5'd0,command[i],2'b00};
        #(HALF-SETUP);
        // Closed aperture. A transition exactly at either endpoint fails.
        #1;
        if (at_master[0]!==expected[i]) early_bad=early_bad+1;
        #(SETUP-1);
        edge_time=$time;
        measuring=1;
        ui[1]=1;
        // Let same-time continuous assignments settle before checking the bit.
        #1;
        if (changed>=edge_time) min_setup=0;
        else if (edge_time-changed<min_setup) min_setup=edge_time-changed;
        if (at_master[0]!==expected[i]) wrong=wrong+1;
        if (at_master[7:1]!==0 || enables!==0) $fatal(1,"unexpected status or drive");
        edges=edges+1;
        #(HALF-1);
        ui[1]=0;
      end
      #(HALF);
      ui=1;
      #(8*16666);
      measuring=0;
    end
  endtask

  reg pass;
  task automatic trial(input integer delay_ps);
    begin
      outbound=delay_ps/2;
      inbound=delay_ps-outbound;
      rst_n=0; ui=1;
      repeat (12) @(negedge clk);
      rst_n=1;
      repeat (8) @(negedge clk);
      min_setup=1000000; min_hold=1000000;
      wrong=0; edges=0; early_bad=0;
      transfer(48'h600600000000,48'h4f4d00000000); // READ rolling CRC after reset
      transfer(48'h000000000000,48'h4f4dffffffff);
      pass=(wrong==0 && early_bad==0 && min_setup>SETUP && min_hold>HOLD);
      $display("ROW,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d",delay_ps,outbound,inbound,
        edges,wrong,early_bad,min_setup,min_hold,pass);
      $fflush();
    end
  endtask

  integer d,lo,hi,mid;
  initial begin
    $sdf_annotate("cells.sdf",core);
    lo=-1; hi=-1;
    for (d=0;d<=30000;d=d+1000) begin
      trial(d);
      if (pass && hi==-1) lo=d;
      if (!pass && hi==-1) hi=d;
    end
    if (lo<0 || hi<0) $fatal(1,"threshold not bracketed");
    while (hi-lo>1) begin
      mid=(lo+hi)/2;
      trial(mid);
      if (pass) lo=mid;
      else hi=mid;
    end
    $display("BRACKET,%0d,%0d",lo,hi);
    $finish;
  end
endmodule
