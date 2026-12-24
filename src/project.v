// SPDX-License-Identifier: Apache-2.0
// Tiny Tapeout template interface, replaced example with Interval.
`default_nettype none
module tt_um_ankitraj_interval (
    input wire [7:0] ui_in,
    output wire [7:0] uo_out,
    input wire [7:0] uio_in,
    output wire [7:0] uio_out,
    output wire [7:0] uio_oe,
    input wire ena, clk, rst_n
);
    wire reset = !rst_n || !ena;
    // Bundled data: the host keeps the command stable until it sees ack.
    // Request takes one extra clock beyond the payload's two sampling flops.
    (* async_reg = "true" *) reg [7:0] ui_meta, ui_sync, pin_meta, pins;
    reg request, ack;
    wire [3:0] nibble = ui_sync[3:0];
    wire [2:0] cmd = ui_sync[6:4];
    wire event_in = request != ack;
    wire clear = reset || (event_in && cmd == 0);
    wire running, partial;
    wire [3:0] fault;
    wire [6:0] length, pc;
    wire [11:0] elapsed;
    wire [7:0] rx, data_out;
    wire [23:0] word;
    reg [3:0] index, response;
    wire idle_cmd = event_in && !running && (fault == 0);
    wire bad_start = partial || length == 0;
    wire load_error = idle_cmd && ((cmd == 5 && bad_start) ||
                        (cmd == 1 && length[6]) || cmd == 7);
    wire start = idle_cmd && cmd == 5 && !bad_start;

    always @(posedge clk) begin
        if (reset) begin
            ui_meta <= 0;
            ui_sync <= 0;
            pin_meta <= 0;
            pins <= 0;
            request <= 0;
            ack <= 0;
        end else begin
            ui_meta <= ui_in;
            ui_sync <= ui_meta;
            request <= ui_sync[7];
            ack <= request;
            pin_meta <= uio_in;
            pins <= pin_meta;
        end
        if (clear) begin
            index <= 0;
            response <= 0;
        end else if (event_in) begin
            if (cmd == 2) index <= nibble;
            if (cmd == 6) begin
                case (nibble)
                    0: response <= data_out[3:0];
                    1: response <= data_out[7:4];
                    2: response <= pc[3:0];
                    3: response <= {1'b0,pc[6:4]};
                    4: response <= fault;
                    5: response <= elapsed[3:0];
                    6: response <= elapsed[7:4];
                    7: response <= elapsed[11:8];
                    8: response <= rx[3:0];
                    9: response <= rx[7:4];
                    10: response <= pins[3:0];
                    11: response <= pins[7:4];
                    12: response <= length[3:0];
                    13: response <= {1'b0,length[6:4]};
                    default: response <= 0;
                endcase
            end
        end
    end

    interval_store store (
        .clk(clk), .clear(clear), .append(idle_cmd && cmd == 1),
        .nibble(nibble), .address(pc[5:0]), .word(word),
        .length(length), .partial(partial)
    );
    interval_engine engine (
        .clk(clk), .clear(clear), .start(start), .load_error(load_error),
        .length(length), .word(word), .pins(pins), .index(index),
        .nibble(nibble), .write_lo(idle_cmd && cmd == 3),
        .write_hi(idle_cmd && cmd == 4), .drive(uio_out), .oe(uio_oe),
        .running(running), .fault(fault), .pc(pc), .elapsed(elapsed),
        .rx(rx), .data_out(data_out)
    );
    assign uo_out = {ack,running,|fault,partial,response};
endmodule
