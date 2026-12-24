// SPDX-License-Identifier: Apache-2.0
`default_nettype none
module interval_engine (
    input wire clk, clear, start, load_error,
    input wire [6:0] length,
    input wire [23:0] word,
    input wire [7:0] pins,
    input wire [3:0] index, nibble,
    input wire write_lo, write_hi,
    output reg [7:0] drive, oe,
    output reg running,
    output reg [3:0] fault,
    output reg [6:0] pc,
    output reg [11:0] elapsed,
    output reg [7:0] rx,
    output wire [7:0] data_out
);
    localparam HALT=4'h0, PIN=4'h1, SEND=4'h2, SAMPLE=4'h3, IMM=4'h4,
        COUNT=4'h5, LOOP=4'h6, JMP=4'h7, TEST=4'h8, AWAIT=4'h9,
        LOAD=4'ha, SAVE=4'hb, DELAY=4'hc, BUS=4'hd, LATE=4'he;
    reg [7:0] data [0:15];
    reg [7:0] tx, count;
    reg [11:0] delay_left, waited;
    wire [3:0] op = word[23:20];
    wire [11:0] span = word[19:8]; // extra cycles, or last permitted WAIT offset
    wire [7:0] arg = word[7:0];
    wire [2:0] pin = arg[2:0];
    wire serial = arg[3] ? tx[7] : tx[0];
    wire match = pins[pin] == arg[3];
    wire [6:0] target = {1'b0, arg[5:0]};
    assign data_out = data[index];

    // Check the canonical encoding, including reserved bits on branches.
    reg illegal;
    always @* begin
        case (op)
            HALT: illegal = |word[19:0];
            PIN: illegal = (|arg[7:5]) || (&arg[4:3]);
            SEND: illegal = |arg[7:5];
            SAMPLE, AWAIT, LOAD, SAVE: illegal = |arg[7:4];
            COUNT: illegal = (arg == 0);
            LOOP: illegal = (|arg[7:6]) || (count == 0);
            JMP, LATE: illegal = |arg[7:6];
            TEST: illegal = |word[19:10];
            DELAY: illegal = |arg;
            IMM, BUS: illegal = 1'b0;
            default: illegal = 1'b1;
        endcase
    end

    integer k;
    always @(posedge clk) begin
        if (clear) begin
            running <= 0;
            fault <= 0;
            drive <= 0;
            oe <= 0;
            pc <= 0;
            delay_left <= 0;
            waited <= 0;
            elapsed <= 0;
            count <= 0;
            tx <= 0;
            rx <= 0;
            for (k=0; k<16; k=k+1) data[k] <= 0;
        end else if (load_error) begin
            fault <= 1;
            oe <= 0;
            running <= 0;
        end else if (!running) begin
            if (write_lo) data[index][3:0] <= nibble;
            if (write_hi) data[index][7:4] <= nibble;
            if (start) begin
                running <= 1;
                pc <= 0;
                delay_left <= 0;
                waited <= 0;
                elapsed <= 0;
                count <= 0;
                tx <= 0;
                rx <= 0;
            end
        end else if (delay_left != 0) begin
            delay_left <= delay_left - 1'b1;
        end else if (pc >= length || illegal) begin
            fault <= (pc >= length) ? 4'd2 : 4'd3;
            oe <= 0;
            running <= 0;
        end else if (op == AWAIT) begin
            // Matching on the final sample wins over timeout.
            if (match) begin
                elapsed <= waited;
                waited <= 0;
                pc <= pc + 1'b1;
            end else if (waited == span) begin
                elapsed <= waited;
                fault <= 4;
                running <= 0;
                oe <= 0;
            end else waited <= waited + 1'b1;
        end else begin
            pc <= pc + 1'b1;
            delay_left <= span;
            case (op)
                HALT: begin running <= 0; pc <= pc; end
                PIN: begin
                    drive[pin] <= arg[3];
                    oe[pin] <= !arg[4];
                end
                SEND: begin
                    drive[pin] <= !arg[4] && serial;
                    oe[pin] <= !arg[4] || !serial;
                    tx <= arg[3] ? {tx[6:0],1'b0} : {1'b0,tx[7:1]};
                end
                SAMPLE: rx <= arg[3] ? {rx[6:0],pins[pin]} : {pins[pin],rx[7:1]};
                IMM: tx <= arg;
                COUNT: count <= arg;
                LOOP: begin
                    count <= count - 1'b1;
                    if (count > 1) pc <= target;
                end
                JMP: pc <= target;
                TEST: begin
                    delay_left <= 0;
                    if (pins[word[8:6]] == word[9]) pc <= target;
                end
                LOAD: tx <= data[arg[3:0]];
                SAVE: data[arg[3:0]] <= rx;
                BUS: drive <= arg;
                LATE: begin
                    delay_left <= 0;
                    if (elapsed >= span) pc <= target;
                end
                default: begin end // DELAY
            endcase
        end
    end
endmodule
