// SPDX-License-Identifier: Apache-2.0
`default_nettype none
// Append-only loader. No memory reset tree: length hides all stale words.
module interval_store (
    input wire clk, clear, append,
    input wire [3:0] nibble,
    input wire [5:0] address,
    output wire [23:0] word,
    output reg [6:0] length,
    output wire partial
);
    reg [23:0] code [0:63];
    reg [19:0] staging;
    reg [2:0] phase;
    assign word = code[address];
    assign partial = phase != 0;
    always @(posedge clk) begin
        if (clear) begin
            length <= 0;
            staging <= 0;
            phase <= 0;
        end else if (append && !length[6]) begin
            staging <= {staging[15:0], nibble};
            if (phase == 5) begin
                code[length[5:0]] <= {staging, nibble};
                length <= length + 1'b1;
                phase <= 0;
            end else phase <= phase + 1'b1;
        end
    end
endmodule
