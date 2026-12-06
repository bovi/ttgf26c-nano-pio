// SPDX-License-Identifier: Apache-2.0
`default_nettype none
module tt_um_bovi_nano_pio (
    input wire [7:0] ui_in, uio_in,
    output wire [7:0] uo_out, uio_out, uio_oe,
    input wire ena, clk, rst_n
);
    localparam HALT=3'd0, SET=3'd1, OUT_BIT=3'd2, SHIFT=3'd3,
               LOOP=3'd4, WAIT_PIN=3'd5, DELAY=3'd6;
    wire selected = ena && rst_n;
    reg req_meta, req;
    reg [3:0] pin_meta, pin_sync;
    always @(posedge clk) begin
        req_meta <= selected && uio_in[5];
        req <= selected && req_meta;
        pin_meta <= uio_in[3:0];
        pin_sync <= pin_meta;
    end

    reg [7:0] words [0:7];
    reg [2:0] pc;
    wire [7:0] insn = words[pc];
    wire [2:0] op = insn[7:5];
    wire [1:0] pin = insn[1:0];
    reg [3:0] count, remaining;
    reg [4:0] elapsed;
    reg [3:0] initial_pins, drive_mask, pins;
    reg [7:0] data;
    reg loading, fault, running, ack;
    assign uo_out = data;
    assign uio_out = {3'b000, ack, pins};
    assign uio_oe = {3'b000, selected, (selected && running ? drive_mask : 4'b0)};

    wire [1:0] command = uio_in[7:6];
    wire accept = selected && req && !ack && !running;
    wire room = loading && count < 8 && !fault;
    always @(posedge clk)
        if (accept && command == 1 && room)
            words[count[2:0]] <= ui_in;

    wire branch = op == LOOP && remaining > 1;
    wire stall = (op == WAIT_PIN && pin_sync[pin] != insn[2])
              || (op == DELAY && elapsed != insn[4:0]);
    wire bad_operand = (op == HALT && |insn[4:0])
                    || ((op == SET || op == LOOP || op == WAIT_PIN) && |insn[4:3])
                    || ((op == OUT_BIT || op == SHIFT) && |insn[4:2]);
    wire bad_instruction = op == 7 || bad_operand || (op == LOOP && remaining == 0)
                        || (pc == 7 && op != HALT && !stall && !branch);

    // Clearing between instructions also initializes the counter before EXEC.
    always @(posedge clk)
        if (selected && running && op == DELAY && elapsed != insn[4:0])
            elapsed <= elapsed + 1'b1;
        else
            elapsed <= 0;

    always @(posedge clk) begin
        if (!selected) begin
            count <= 0;
            loading <= 0;
            fault <= 0;
            running <= 0;
            ack <= 0;
            data <= 0;
        end else if (running) begin
            if (bad_instruction || op == HALT) begin
                running <= 0;
                ack <= 1;
                if (bad_instruction) begin
                    fault <= 1;
                    data <= 0;
                end
            end else if (!stall) begin
                pc <= branch ? insn[2:0] : pc + 1'b1;
                case (op)
                    SET: pins[pin] <= insn[2];
                    OUT_BIT: pins[pin] <= data[7];
                    SHIFT: data <= {data[6:0], pin_sync[pin]};
                    LOOP: remaining <= remaining - 1'b1;
                    default: ;
                endcase
            end
        end else if (!req) begin
            // Park the pad data during the return-to-zero handshake. It must
            // already be stable when EXEC asserts the output enables.
            pins <= initial_pins;
            ack <= 0;
        end else if (!ack) begin
            ack <= 1;
            case (command)
                0: begin
                    {initial_pins, drive_mask} <= ui_in;
                    count <= 0;
                    loading <= 1;
                    fault <= 0;
                    data <= 0;
                end
                1: begin
                    if (room) begin
                        count <= count + 1'b1;
                        data <= {4'b0, count + 4'd1};
                    end else begin
                        fault <= 1;
                        data <= {4'b1000, count};
                    end
                end
                2: begin
                    if (count == 8 && !fault) begin
                        data <= ui_in;
                        remaining <= 8;
                        pc <= 0;
                        running <= 1;
                        ack <= 0;
                    end else begin
                        data <= 0;
                        fault <= 1;
                    end
                end
                3: data <= {fault, 3'b0, count};
            endcase
        end
    end
    wire _unused = uio_in[4];
endmodule
