// SPDX-License-Identifier: Apache-2.0
`default_nettype none
module target(input wire clk, uart_rx_pin, output wire uart_tx_pin, inout wire [3:0] pads);
    // Divide the iCEstick crystal to a 1 MHz tile clock.
    reg [2:0] divider = 0;
    reg tile_clk = 0;
    always @(posedge clk)
        if (divider == 5) begin
            divider <= 0;
            tile_clk <= !tile_clk;
        end else divider <= divider + 1'b1;

    reg [2:0] startup = 0;
    always @(posedge tile_clk) startup <= {startup[1:0], 1'b1};

    reg [1:0] command = 0;
    reg [7:0] payload = 0;
    reg req = 0;
    wire [7:0] reply, levels, enables;
    tt_um_bovi_nano_pio tile(.clk(tile_clk), .ena(1'b1), .rst_n(startup[2]),
        .ui_in(payload), .uo_out(reply), .uio_in({command, req, 1'b0, pads}),
        .uio_out(levels), .uio_oe(enables));
    genvar n;
    generate for (n=0; n<4; n=n+1) begin : pad
        assign pads[n] = enables[n] ? levels[n] : 1'bz;
    end endgenerate

    wire received, tx_busy;
    wire [7:0] rx;
    reg [7:0] tx_data;
    reg send = 0;
    bench_uart uart(.clk(clk), .rx(uart_rx_pin), .rx_valid(received), .rx_data(rx),
        .tx(uart_tx_pin), .tx_start(send), .tx_data(tx_data), .tx_busy(tx_busy));
    localparam COMMAND=0, PAYLOAD=1, WAIT_ACK=2, RELEASE=3;
    reg [1:0] state = COMMAND;
    always @(posedge clk) begin
        send <= 0;
        case (state)
            COMMAND: if (received) begin
                command <= rx[1:0];
                state <= PAYLOAD;
            end
            PAYLOAD: if (received) begin
                payload <= rx;
                req <= 1;
                state <= WAIT_ACK;
            end
            WAIT_ACK: if (levels[4]) begin
                tx_data <= reply;
                req <= 0;
                state <= RELEASE;
            end
            RELEASE: if (!levels[4] && !tx_busy) begin
                send <= 1;
                state <= COMMAND;
            end
        endcase
    end
endmodule
