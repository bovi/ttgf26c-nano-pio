// SPDX-License-Identifier: Apache-2.0
// All top-level inputs are unconstrained. Only temporal claims are qualified
// by observing a clocked reset/deselection, as required by the host protocol.
module pad_properties(input clk, rst_n, ena, input [7:0] ui_in, uio_in, output ok);
    wire [7:0] data, levels, oe;
    wire selected = ena && rst_n;
    wire driving = |oe[3:0];
    wire running, fault, loading;
    wire [3:0] count, remaining, pin_sync;
    wire [2:0] pc;
    wire [4:0] elapsed;
    wire [7:0] insn;
    tt_um_bovi_nano_pio tile(.clk(clk), .rst_n(rst_n), .ena(ena),
        .ui_in(ui_in), .uio_in(uio_in), .uo_out(data), .uio_out(levels), .uio_oe(oe),
        .running(running), .fault(fault), .count(count), .loading(loading),
        .pc(pc), .remaining(remaining), .elapsed(elapsed), .insn(insn), .pin_sync(pin_sync));

    reg initialized = 0;
    reg prev_selected, prev_driving, prev_ack;
    reg [3:0] prev_mask, prev_levels;
    reg [7:0] prev_reply;
    // If a host holds REQ through the two synchronization stages, a reply
    // that has already been acknowledged must remain held at the next edge.
    reg [2:0] req_history;
    always @(posedge clk) begin
        if (!selected)
            initialized <= 1;
        prev_selected <= selected;
        prev_driving <= driving;
        prev_ack <= levels[4];
        prev_mask <= oe[3:0];
        prev_levels <= levels[3:0];
        prev_reply <= data;
        req_history <= {req_history[1:0], selected && uio_in[5]};
    end

    // Reconstruct the service edge independently from pin history. At this
    // edge the synchronizer presents REQ from two samples ago.
    wire service = selected && prev_selected && req_history[1] && !running && !levels[4];
    reg prev_begin, prev_append, prev_status, prev_loading, prev_fault;
    reg [3:0] prev_count;
    always @(posedge clk) begin
        prev_begin <= service && uio_in[7:6] == 0;
        prev_append <= service && uio_in[7:6] == 1;
        prev_status <= service && uio_in[7:6] == 3;
        prev_count <= count;
        prev_loading <= loading;
        prev_fault <= fault;
    end

    wire pad_ownership = oe[7:4] == {3'b0, selected} && (selected || !driving);
    wire reset_clean = prev_selected || (!driving && !levels[4] && data == 0 &&
                                          !loading && count == 0 && !fault && !running);
    wire engine_valid = (count <= 8) && (loading || count == 0) &&
                        (!running || (!levels[4] && !fault && count == 8));
    wire pad_turnaround = !(driving && levels[4]) &&
        (!(prev_selected && driving) ||
         (prev_driving ? oe[3:0] == prev_mask : levels[3:0] == prev_levels));
    wire held_reply = !(prev_selected && prev_ack && (&req_history)) ||
                      (levels[4] && data == prev_reply);

    wire appended = prev_append && prev_loading && !prev_fault && prev_count < 8;
    wire [3:0] expected_count = prev_begin ? 0 : prev_count + {3'b0, appended};
    wire loader_valid = !prev_selected || (count == expected_count &&
        (prev_begin ? (loading && !fault && levels[4] && data == 0) :
                      (loading == prev_loading && (!prev_fault || fault))));
    wire append_reply = !prev_append || (levels[4] && fault == !appended &&
                                         data == {!appended, 3'b0, expected_count});
    wire status_reply = !prev_status || (levels[4] && data == {prev_fault, 3'b0, prev_count});

    // A loop consumes a pass, a forward step consumes an address, and each
    // DELAY tick consumes time. The unsigned rank thus bounds active steps.
    wire [11:0] rank = {remaining, ~pc, ~elapsed};
    wire blocked_wait = insn[7:3] == 5'b10100 && pin_sync[insn[1:0]] != insn[2];
    reg [11:0] prev_rank;
    reg prev_running, prev_blocked;
    always @(posedge clk) begin
        prev_running <= running;
        prev_rank <= rank;
        prev_blocked <= blocked_wait;
    end

    wire timer_valid = !running || (remaining <= 8 &&
        (insn[7:5] == 6 ? elapsed <= insn[4:0] : elapsed == 0));
    wire progress = !(prev_selected && prev_running) ||
        (prev_blocked ? (running && rank == prev_rank && data == prev_reply &&
                         levels[3:0] == prev_levels) :
                        (running ? rank < prev_rank : levels[4]));

    assign ok = pad_ownership && (!initialized || (reset_clean && engine_valid &&
                timer_valid && progress && pad_turnaround && held_reply && loader_valid && append_reply && status_reply));
endmodule
