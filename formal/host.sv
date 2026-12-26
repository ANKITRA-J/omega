// SPDX-License-Identifier: Apache-2.0
// Check at the synchronized host input, with no assumed clock spacing.
module host_proof(input clk);
    (* anyseq *) reg cs_n, sck, mosi, reset;
    (* anyseq *) reg [31:0] reply;
    wire valid,bad,miso;
    wire [31:0] digest,crc;
    wire [47:0] packet;
    wire [5:0] count;
    wire old_cs,old_sck;
    reg started=0;
    wire clear=!started || reset;
    omega_host dut(.clk(clk),.reset(clear),.cs_n(cs_n),.sck(sck),.mosi(mosi),
        .reply(reply),.valid(valid),.bad(bad),.miso(miso),.packet(packet),
        .digest(digest),.count(count),.old_cs(old_cs),.old_sck(old_sck),.crc(crc));

    // A separate right-shifting, reflected representation of the serial FCS.
    function automatic [31:0] reverse(input [31:0] x);
        integer i;
        for(i=0;i<32;i=i+1) reverse[i]=x[31-i];
    endfunction
    reg [31:0] fcs;
    wire rise_sclk=!cs_n && !old_cs && sck && !old_sck;
    wire commit=cs_n && !old_cs && !clear;
    wire update=packet[47:44]==1 || packet[47:44]==2;
    always @(posedge clk) begin
        started<=1;
        if(clear) fcs<=0;
        else if(!cs_n && old_cs) fcs<=reverse(digest);
        else if(rise_sclk) fcs<=(fcs>>1) ^ ((fcs[0]^mosi) ? 32'hedb88320 : 0);
        if(started) begin
            assert(count<=49);
            assert(crc==reverse(fcs));
            assert(valid==$past(commit && count==48));
            assert(bad==$past(commit && count!=48));
            if($past(clear)) begin
                assert(count==0 && digest==32'hffffffff && !valid && !bad);
                assert(old_cs && !old_sck && packet==0);
            end else begin
                assert(old_cs==$past(cs_n) && old_sck==$past(sck));
                if($past(!cs_n && old_cs)) begin
                    assert(count==0);
                    assert(miso==0); // high bit of response signature 0x4f4d
                end else if($past(rise_sclk)) begin
                    assert(count==($past(count)==49 ? 49 : $past(count)+1));
                    assert(packet=={$past(packet[46:0]),$past(mosi)});
                end else begin
                    assert(count==$past(count));
                    assert(packet==$past(packet));
                end
                if(valid && update) assert(digest==reverse(fcs));
                else if(valid && packet[47:44]==5) assert(digest==32'hffffffff);
                else assert(digest==$past(digest));
            end
            cover(bad && count==1);
        end
    end
endmodule
