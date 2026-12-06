// SPDX-License-Identifier: Apache-2.0
// 12 MHz / 104 clocks per bit = 115385 baud, 8 data bits, one stop bit.
module bench_uart (
    input wire clk, rx, tx_start,
    input wire [7:0] tx_data,
    output wire tx, tx_busy,
    output reg [7:0] rx_data,
    output reg rx_valid = 0
);
    reg [1:0] rx_sync = 3;
    reg [6:0] rx_timer = 0;
    reg [3:0] rx_bit = 0;
    always @(posedge clk) begin
        rx_sync <= {rx_sync[0], rx};
        rx_valid <= 0;
        if (rx_bit == 0) begin
            if (!rx_sync[1]) begin
                rx_timer <= 51;
                rx_bit <= 1;
            end
        end else if (rx_timer != 0) rx_timer <= rx_timer - 1'b1;
        else begin
            rx_timer <= 103;
            rx_bit <= rx_bit + 1'b1;
            case (rx_bit)
                1: if (rx_sync[1]) rx_bit <= 0; // false start
                10: begin
                    rx_valid <= rx_sync[1];
                    rx_bit <= 0;
                end
                default: rx_data <= {rx_sync[1], rx_data[7:1]};
            endcase
        end
    end

    reg [9:0] tx_shift = 10'h3ff;
    reg [6:0] tx_timer = 0;
    reg [3:0] tx_bits = 0;
    assign tx = tx_shift[0];
    assign tx_busy = tx_bits != 0;
    always @(posedge clk) begin
        if (tx_start && !tx_busy) begin
            tx_shift <= {1'b1, tx_data, 1'b0};
            tx_bits <= 10;
            tx_timer <= 103;
        end else if (tx_busy) begin
            if (tx_timer != 0) tx_timer <= tx_timer - 1'b1;
            else begin
                tx_shift <= {1'b1, tx_shift[9:1]};
                tx_bits <= tx_bits - 1'b1;
                tx_timer <= 103;
            end
        end
    end
endmodule
