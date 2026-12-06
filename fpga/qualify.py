"""Qualify uploaded Nano PIO programs against an independent Open PIO peer."""
import argparse
import json
from pathlib import Path
import sys
import termios

import serial


def edges(trace, lane):
    return [(tick, (new >> lane) & 1) for (_, old), (tick, new) in zip(trace, trace[1:])
            if (old ^ new) & (1 << lane)]


def uart_frame(value):
    return [0] + [(value >> bit) & 1 for bit in range(8)] + [1]


def check_uart_edges(trace, value, ticks):
    changes = edges(trace, 0)
    frame = uart_frame(value)
    expected = [(i * ticks, level) for i, level in enumerate(frame)
                if level != (frame[i-1] if i else 1)]
    assert [level for _, level in changes] == [level for _, level in expected], (value, trace)
    offsets = [t - changes[0][0] for t, _ in changes]
    assert all(abs(t - want) <= 1 for t, (want, _) in zip(offsets, expected)), (value, offsets, expected)
    return offsets


def run(port, peer, script_type):
    def command(op, payload=0):
        port.write(bytes([op, payload]))
        response = port.read(1)
        if not response:
            raise TimeoutError(f"missing reply to {op=} {payload=:02x}")
        return response[0]

    def upload(config, image):
        assert command(0, config) == 0
        for count, word in enumerate(bytes.fromhex(image), 1):
            assert command(1, word) == count
        assert command(3) == 8

    upload(0x8b, '23 41 24 62 20 81 27 00')
    results = []
    def spi_transfer(tx, wire_reply, expected_rx, delays=None):
        script = script_type()
        initial = wire_reply >> 7
        script.drive(2, initial if delays is None else 1 ^ initial)
        script.wait(3, 0)
        for bit in range(7, -1, -1):
            if delays is not None:
                script.delay(delays[0] if bit == 7 else delays[1])
            if bit != 7 or delays is not None:
                script.drive(2, wire_reply >> bit & 1)
            script.wait(0, 1)
            script.wait(0, 0)
        script.wait(3, 1)
        script.drive(2, None)
        peer.arm(script, 15)
        rx = command(2, tx)
        trace = peer.finish()
        cs = edges(trace, 3)
        assert [level for _, level in cs] == [0, 1], trace
        clock = [(t, v) for t, v in edges(trace, 0) if cs[0][0] < t < cs[1][0]]
        assert [level for _, level in clock] == [1, 0] * 8, trace
        levels = dict(trace)
        for lane, value in [(1, tx), (2, wire_reply)]:
            captured = sum(((levels[t] >> lane) & 1) << (7-i)
                           for i, (t, _) in enumerate(clock[::2]))
            assert captured == value, (lane, value, captured, trace)
        high = [fall-rise for (rise, _), (fall, _) in zip(clock[::2], clock[1::2])]
        low = [rise-fall for (rise, _), (fall, _) in zip(clock[2::2], clock[1::2])]
        assert all(abs(t-24) <= 1 for t in high) and all(abs(t-36) <= 1 for t in low), trace
        assert rx == expected_rx, (rx, expected_rx, trace)
        result = dict(tx=tx, rx=rx, high_ticks=high, low_ticks=low, trace=trace)
        if delays is not None:
            # The alternating reply changes once after every launch edge.
            changes = [t for t, _ in edges(trace, 2) if cs[0][0] < t < cs[1][0]]
            launches = [cs[0][0]] + [t for t, _ in clock[1:-1:2]]
            assert len(changes) == len(launches) == 8, trace
            result['miso_delay_ticks'] = [t-edge for t, edge in zip(changes, launches)]
            result['wire_reply'] = wire_reply
        return result

    for tx, expected in [(0xa5, 0x3c), (0, 0xff), (0xff, 0), (0x69, 0x96)]:
        results.append(spi_transfer(tx, expected, expected))
    # Keep the four example traces and summarize the longer repeated-EXEC run.
    widths_high, widths_low = set(), set()
    for tx in range(256):
        expected = (73 * tx + 37) & 255
        result = spi_transfer(tx, expected, expected)
        widths_high.update(result['high_ticks'])
        widths_low.update(result['low_ticks'])

    delayed = []
    for reply in (0xaa, 0x55):
        for first, later, want in ((2, 12, reply), (16, 12, reply ^ 0x80),
                                   (2, 26, (reply & 0x80) | (reply >> 1))):
            result = spi_transfer(0x3c, reply, want, (first, later))
            first_seen, *later_seen = result['miso_delay_ticks']
            assert 0 < first_seen < 24 and all(0 < t < 36 for t in later_seen), result
            assert (first_seen < 12) == (first == 2), result
            assert all((t < 24) == (later == 12) for t in later_seen), result
            delayed.append(result)

    upload(8, 'a6 27 c2 23 00 00 00 00')
    script = script_type()
    script.drive(2, 0)
    script.wait(3, 0)  # P3 begins driving low when EXEC starts.
    script.delay(480)
    script.drive(2, 1)
    script.wait(3, 1)
    script.wait(3, 0)
    script.drive(2, None)
    peer.arm(script, 12)
    assert command(2, 0x53) == 0x53
    trace = peer.finish()
    p3 = edges(trace, 3)
    start, rise, fall = p3[:3]
    trigger, = [t for t, level in edges(trace, 2) if level and t > start[0]]
    assert [start[1], rise[1], fall[1]] == [0, 1, 0], trace
    assert trigger-start[0] >= 480 and 0 < rise[0]-trigger <= 60, trace
    assert abs(fall[0]-rise[0]-48) <= 1, trace
    assert command(1) == 0x88 and command(2) == 0 and command(3) == 0x88
    assert command(0) == 0 and command(3) == 0
    uart_tx, uart_rx = [], []
    samples = (0x00, 0xff, 0x55, 0xaa, 0x96, 0x01, 0x80)
    upload(0x11, '20 D2 40 D0 60 82 24 00')
    for value in samples:
        script = script_type()
        script.wait(0, 0)
        script.delay(2500)  # Observe the entire 8N1 frame, including idle after stop.
        peer.arm(script, 1)
        command(2, int(f'{value:08b}'[::-1], 2))
        offsets = check_uart_edges(peer.finish(), value, 240)
        uart_tx.append(dict(byte=value, edges=offsets))

    upload(0, 'A0 DC 60 D1 82 00 00 00')
    for ticks in (235, 240, 245):
        for value in samples:
            script = script_type()
            for level in uart_frame(value):
                script.drive(0, level)
                script.delay(ticks - 2)  # DRIVE takes two peer clocks.
            script.drive(0, None)
            # Arm the receiver before starting the peer's asynchronous frame.
            port.write(bytes([2, 0]))
            port.flush()
            peer.arm(script, 1)
            reply = port.read(1)
            assert reply == bytes([int(f'{value:08b}'[::-1], 2)]), (value, ticks, reply)
            offsets = check_uart_edges(peer.finish(), value, ticks)
            uart_rx.append(dict(byte=value, ticks_per_bit=ticks, edges=offsets))
    return dict(peer_hz=12000000, tile_hz=1000000, spi=results, delayed_spi=delayed,
                uart_tx=uart_tx, uart_rx=uart_rx,
                sweep=dict(transfers=256, high_ticks=sorted(widths_high), low_ticks=sorted(widths_low)),
                trigger_wait_ticks=trigger-start[0], pulse_ticks=fall[0]-rise[0], pulse_trace=trace)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Qualification requires Python assertions to be enabled')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('target')
    parser.add_argument('instrument')
    parser.add_argument('--open-pio', type=Path, default=Path(__file__).parent/'build/open-pio')
    args = parser.parse_args()
    sys.path[:0] = [str(args.open_pio/'tools'), str(args.open_pio/'fpga/protocol-peer')]
    from pio import connect
    from peer import Peer, Script
    with serial.Serial(args.target, 115200, timeout=2, exclusive=True) as a:
        with connect(args.instrument, termios.B500000) as b:
            try:
                print(json.dumps(run(a, Peer(b), Script), indent=2))
            finally:
                b.command(0)
