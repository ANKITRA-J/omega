// SPDX-License-Identifier: Apache-2.0
// A symbolic address checks all program locations without a second 64-word RAM.
module loader(input clk);
    (* anyconst *) reg [5:0] address;
    (* anyseq *) reg clear, append;
    (* anyseq *) reg [3:0] nibble;
    wire [6:0] length;
    wire partial;
    wire [23:0] word;
    // Yosys exposes these existing registers only in the verification model.
    wire [19:0] staging;
    wire [2:0] phase;
    interval_store dut(.clk(clk), .clear(clear), .append(append), .nibble(nibble),
                       .address(address), .word(word), .length(length), .partial(partial),
                       .phase(phase), .staging(staging));

    reg valid = 0;
    reg [23:0] expected;
    reg [2:0] digits;
    reg [6:0] committed;
    reg [23:0] history;
    always @(posedge clk) begin
        valid <= 1;
        if (!valid) assume(clear);
        if (valid) begin
            assert(length == committed && length <= 64);
            assert(phase == digits && digits <= 5);
            assert(staging == history[19:0]);
            assert(partial == (digits != 0));
            if (address < length) assert(word == expected);
        end
        if (clear) begin
            digits <= 0;
            committed <= 0;
            history <= 0;
        end else if (append && committed < 64) begin
            history <= {history[19:0],nibble};
            if (digits == 5) begin
                digits <= 0;
                committed <= committed + 1'b1;
                if (address == committed) expected <= {history[19:0],nibble};
            end else digits <= digits + 1'b1;
        end
    end
endmodule
