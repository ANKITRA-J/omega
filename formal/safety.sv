// SPDX-License-Identifier: Apache-2.0
// Arbitrary instruction stream. The host may clear at any time, never
// starts a running/faulted engine, and cannot override an active program.
module safety(input clk);
    (* anyseq *) reg clear, start, load_error, lo, hi;
    (* anyseq *) reg [6:0] length;
    (* anyseq *) reg [23:0] word;
    (* anyseq *) reg [7:0] pins;
    (* anyseq *) reg [3:0] index, nibble;
    wire [7:0] drive, oe, rx, data_out;
    wire running;
    wire [3:0] fault;
    wire [6:0] pc;
    wire [11:0] elapsed;
    interval_engine dut(clk, clear, start, load_error, length, word, pins,
        index, nibble, lo, hi, drive, oe, running, fault, pc, elapsed, rx, data_out);
    reg valid = 0;
    reg safe_stream = 0;
    reg first = 0;
    wire safe_word = (word[23:20] != 1 || !word[3]) &&
                     (word[23:20] != 2 || word[4]) &&
                     (word[23:20] != 13 || word[7:0] == 0);
    wire issued_wait = first && running && pc == 0 && length != 0 &&
                       word[23:20] == 9 && word[7:4] == 0 &&
                       !clear && !load_error;
    always @(posedge clk) begin
        valid <= 1;
        if (!valid) assume(clear);
        if (running || fault != 0) assume(!start && !load_error);
        assume(!(load_error && start));
        first <= start && !clear;
        if (clear) safe_stream <= 1;
        else if (!safe_word) safe_stream <= 0;
        if (valid) begin
            if ($past(clear)) begin
                assert(!running && fault == 0 && oe == 0 && drive == 0);
                assert(pc == 0 && rx == 0 && elapsed == 0 && data_out == 0);
            end
            if (fault != 0) assert(!running && oe == 0);
            if (safe_stream) assert(drive == 0);
            if ($past(!clear && !running && !load_error)) begin
                assert(oe == $past(oe) && drive == $past(drive));
            end
            if ($past(issued_wait)) begin
                if ($past(pins[word[2:0]] == word[3]))
                    assert(pc == 1 && running && elapsed == 0);
                else if ($past(word[19:8] == 0))
                    assert(!running && fault == 4 && oe == 0);
                else assert(running && pc == 0);
            end
        end
    end
endmodule
