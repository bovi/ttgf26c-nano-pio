# SPDX-License-Identifier: Apache-2.0
import cocotb
from cocotb.triggers import Timer


SPI = bytes.fromhex('23 41 24 62 20 81 27 00')
PULSE = bytes.fromhex('a6 27 c2 23 00 00 00 00')


class Host:
    def __init__(self, dut):
        self.d = dut
        self.inputs = 0
        self.control = 0

    async def tick(self):
        self.d.uio_in.value = self.control | self.inputs
        await Timer(50, unit='ns')
        self.d.clk.value = 1
        await Timer(50, unit='ns')
        self.d.clk.value = 0

    def level(self, bit):
        return int(self.d.uio_out.value[bit])

    @property
    def oe(self):
        return int(self.d.uio_oe.value)

    async def reset(self):
        self.d.clk.value = 0
        self.d.rst_n.value = 0
        self.d.ena.value = 1
        self.d.ui_in.value = 0
        self.control = self.inputs = 0
        for _ in range(4):
            await self.tick()
        assert self.oe == 0
        self.d.rst_n.value = 1
        await self.tick()
        assert self.oe == 16 and self.level(4) == 0

    def request(self, op, payload):
        self.d.ui_in.value = payload
        self.control = op << 6 | 32

    async def release(self):
        self.control &= ~32
        for _ in range(5):
            await self.tick()
            if not self.level(4):
                return
        raise AssertionError('ACK stayed high after REQ fell')

    async def command(self, op, payload=0, observe=None, hold=0):
        self.request(op, payload)
        # At most eight straight-line passes of eight 32-cycle instructions,
        # plus the REQ synchronizer and launch. A blocking WAIT has no deadline.
        for t in range(2052):
            await self.tick()
            if self.level(4):
                break
            if observe:
                observe(t)
        else:
            raise AssertionError(f'no ACK for {op=} {payload=}')
        assert self.oe == 16
        result = int(self.d.uo_out.value)
        for _ in range(hold):
            await self.tick()
            assert self.level(4) and self.oe == 16 and int(self.d.uo_out.value) == result
        await self.release()
        return result

    async def upload(self, cfg, image):
        assert await self.command(0, cfg) == 0
        for n, word in enumerate(image, 1):
            assert await self.command(1, word, hold=3) == n


@cocotb.test()
async def spi_all_bytes(dut):
    h = Host(dut)
    await h.reset()
    await h.upload(0x8b, SPI)
    for tx in range(256):
        expected = (tx * 73 + 37) & 255
        h.inputs = ((expected >> 7) & 1) << 2
        rises, falls, selects = [], [], []
        old_clk, old_cs, wire_tx = 0, 1, 0

        def peripheral(t):
            nonlocal old_clk, old_cs, wire_tx
            if h.oe == 16:
                return
            assert h.oe == 0x1b
            clk, cs = h.level(0), h.level(3)
            if cs != old_cs:
                assert not clk
                selects.append((t, cs))
            if clk != old_clk:
                assert not cs
                if clk:
                    rises.append(t)
                    wire_tx = (wire_tx << 1) | h.level(1)
                else:
                    falls.append(t)
                    if len(falls) < 8:
                        h.inputs = ((expected >> (7-len(falls))) & 1) << 2
            old_clk, old_cs = clk, cs

        assert await h.command(2, tx, peripheral, hold=3) == expected
        assert wire_tx == tx and len(rises) == len(falls) == 8
        assert [level for _, level in selects] == [0, 1]
        assert selects[0][0] < rises[0] < falls[-1] < selects[1][0]
        assert [f-r for f, r in zip(falls, rises)] == [2]*8
        assert [r-f for r, f in zip(rises[1:], falls)] == [3]*7


@cocotb.test()
async def pulse_faults_and_recovery(dut):
    h = Host(dut)
    await h.reset()
    assert await h.command(1) == 0x80
    await h.upload(8, PULSE[:7])
    assert await h.command(2) == 0 and await h.command(3) == 0x87
    await h.upload(8, PULSE)
    assert await h.command(1) == 0x88 and await h.command(2) == 0
    for image in ([op]+[0]*7 for op in (0xe0, 1, 0x28, 0x44, 0x64, 0x88, 0xa8)):
        await h.upload(0, image)
        assert await h.command(2, 0x5a) == 0 and await h.command(3) == 0x88
    for image in ([0xc0]*8, [0x80, 0x80]+[0]*6, [0xc0]*7+[0xc5]):
        await h.upload(0, image)
        assert await h.command(2, 0x5a) == 0 and await h.command(3) == 0x88
    await h.upload(8, PULSE)
    for delay in (0, 23, 70):
        h.inputs = 4 if delay == 0 else 0
        high = []

        def trigger(t):
            if t == delay:
                h.inputs = 4
            if h.oe != 16:
                assert h.oe == 24
                if h.level(3):
                    assert t >= delay
                    high.append(t)

        assert await h.command(2, 0x53, trigger) == 0x53
        assert high == list(range(high[0], high[0]+4))
    for signal in (dut.ena, dut.rst_n):
        h.inputs = 0
        h.request(2, 0)
        for _ in range(12):
            await h.tick()
        assert h.oe == 24 and not h.level(4)
        signal.value = 0
        await Timer(20, unit='ns')
        assert h.oe == 0
        h.control = 0
        for _ in range(4):
            await h.tick()
        signal.value = 1
        assert await h.command(3) == 0
        await h.upload(8, PULSE)


@cocotb.test()
async def pad_data_precedes_drive_enable(dut):
    h = Host(dut)
    await h.reset()
    # Leave all four latches high at HALT; the next EXEC starts them all low.
    await h.upload(0x0f, [0x24, 0x25, 0x26, 0x27, 0, 0, 0, 0])
    assert await h.command(2) == 0
    for idle in (0, 15, 5, 10):
        await h.upload((idle << 4) | 15, [0x24, 0x25, 0x26, 0x27, 0, 0, 0, 0])
        for _ in range(2):
            h.request(2, 0x73)
            before = None
            for _ in range(8):
                if h.oe == 31:
                    break
                before = [h.level(bit) for bit in range(4)]
                await h.tick()
            assert h.oe == 31
            expected = [(idle >> bit) & 1 for bit in range(4)]
            assert before == expected, f'latches before output enable: {before}, expected {expected}'
            assert [h.level(bit) for bit in range(4)] == expected
            for _ in range(5):
                await h.tick()
            assert h.level(4) and h.oe == 16 and int(dut.uo_out.value) == 0x73
            await h.release()


async def compare_program(h, image, cfg, tx, phase):
    from isa_model import transaction

    await h.upload(cfg, image)
    h.request(2, tx)
    mask = cfg & 15
    model = transaction(image, cfg >> 4, tx)
    expected = next(model)
    samples = []
    # The three launch edges transfer REQ and accept EXEC. The synthetic
    # peripheral changes levels independently of instruction boundaries.
    def external(t):
        return (((t + phase) // 3) & 15) ^ 0xb

    for t in range(3):
        h.inputs = external(t)
        samples.append(h.inputs)
        await h.tick()
        assert not h.level(4) and h.oe == (16 if t < 2 else 16 | mask)
    for cycle in range(2100):
        driven = sum(h.level(pin) << pin for pin in range(4) if mask & (1 << pin))
        context = f'image={bytes(image).hex()} cfg={cfg:02x} tx={tx:02x} cycle={cycle}'
        assert not h.level(4) and h.oe == 16 | mask, context
        assert driven == expected & mask, context
        h.inputs = (external(cycle + 3) & (15 ^ mask)) | driven
        sample = samples[-2]  # two synchronizer stages ahead of instruction logic
        samples.append(h.inputs)
        await h.tick()
        try:
            expected = model.send(sample)
        except StopIteration as done:
            reply, fault = done.value
            assert h.level(4) and h.oe == 16, context
            assert int(h.d.uo_out.value) == reply, context
            await h.release()
            assert await h.command(3) == (0x88 if fault else 8), context
            return cycle + 1
    raise AssertionError(f'model did not finish: {image=}, {cfg=}, {tx=}')


@cocotb.test()
async def decode_and_program_differential(dut):
    from random import Random

    h = Host(dut)
    await h.reset()
    rng = Random(0x26c)
    for word in range(256):
        cfg = (word * 137 + 17) & 255
        if 0xa0 <= word <= 0xa7:
            cfg &= ~(1 << (word & 3))  # allow the peer to satisfy the WAIT
        await compare_program(h, [word, 0x63, 0x41, 0, 0, 0, 0, 0],
                              cfg, rng.randrange(256), word)

    # Every combination of starting levels and drive directions, with actual
    # driven pins fed back onto their input buffers.
    for cfg in range(256):
        await compare_program(h, [0x60, 0x61, 0x62, 0x63, 0x40, 0x41, 0x42, 0],
                              cfg, rng.randrange(256), cfg)
    # Compose valid instruction families, including waits on undriven pins.
    legal = [*range(0x20, 0x28), *range(0x40, 0x44), *range(0x60, 0x64),
             *range(0x80, 0x88), *range(0xc0, 0xe0)]
    for _ in range(128):
        cfg = rng.randrange(256)
        waits = [w for w in range(0xa0, 0xa8) if not cfg & (1 << (w & 3))]
        image = rng.choices(legal + waits, k=7) + [0]
        await compare_program(h, image, cfg, rng.randrange(256), rng.randrange(48))
    cycles = await compare_program(h, [0xdf]*6 + [0x80, 0], 0x5f, 0xa7, 0)
    assert cycles == 1545
    await compare_program(h, [0xc0]*7 + [0xa6], 8, 0, 0)  # WAIT at address seven
    await compare_program(h, [0xc0]*7 + [0x87], 8, 0, 0)  # taken LOOP at address seven


@cocotb.test()
async def request_phase_and_live_bus_changes(dut):
    h = Host(dut)
    await h.reset()
    for offset in (1, 23, 49, 51, 77, 99):
        assert await h.command(0) == 0
        # Place both buses first, then raise REQ on either side of a rising edge.
        dut.ui_in.value = 0  # APPEND HALT
        h.control = 0x40
        dut.uio_in.value = h.control
        if offset < 50:
            await Timer(offset, unit='ns')
            dut.uio_in.value = 0x60
            await Timer(50-offset, unit='ns')
            dut.clk.value = 1
            await Timer(50, unit='ns')
        else:
            await Timer(50, unit='ns')
            dut.clk.value = 1
            await Timer(offset-50, unit='ns')
            dut.uio_in.value = 0x60
            await Timer(100-offset, unit='ns')
        dut.clk.value = 0
        h.control = 0x60
        assert not h.level(4)
        for n in range(2 if offset < 50 else 3):
            await h.tick()
            if n < (1 if offset < 50 else 2):
                assert not h.level(4)
        assert h.level(4) and int(dut.uo_out.value) == 1
        # The contract permits changing bundled data after ACK. Leave REQ
        # asserted while presenting every possible command repeatedly.
        for n in range(40):
            h.control = ((n % 4) << 6) | 32
            dut.ui_in.value = (n + 0xe0) & 255
            await h.tick()
            assert h.level(4) and h.oe == 16 and int(dut.uo_out.value) == 1
        await h.release()
        assert await h.command(3) == 1
        for count in range(2, 9):
            assert await h.command(1, 0xff) == count
        assert await h.command(2, 0x79) == 0x79


@cocotb.test()
async def interrupted_uploads_and_transactions(dut):
    h = Host(dut)
    await h.reset()

    async def abort(signal):
        h.control = h.inputs = 0
        dut.uio_in.value = 0
        signal.value = 0
        await Timer(20, unit='ns')
        assert h.oe == 0
        for _ in range(3):
            await h.tick()
            assert h.oe == 0
        signal.value = 1
        await h.tick()
        assert not h.level(4) and h.oe == 16 and int(dut.uo_out.value) == 0
        assert await h.command(3) == 0
        assert await h.command(2, 0xf3) == 0 and await h.command(3) == 0x80

    for signal in (dut.rst_n, dut.ena):
        for length in range(8):
            await h.upload(0xff, SPI[:length])
            assert await h.command(2) == 0
            assert await h.command(1, 0xa5) == 0x80 | length
        for age in (0, 1, 2, 3, 10):
            await h.upload(0x8b, SPI[:7])
            h.request(1, SPI[7])
            for _ in range(age):
                await h.tick()
            await abort(signal)
        # Before launch, while driving each SPI edge, and while holding ACK.
        for age in range(50):
            await h.upload(0x8b, SPI)
            h.request(2, 0xe7)
            for _ in range(age):
                await h.tick()
            await abort(signal)
        for word in (0xdf, 0xa6):
            await h.upload(0xf8, [word] + [0]*7)
            h.request(2, 0xe7)
            for _ in range(25):
                await h.tick()
            assert h.oe == 24 and not h.level(4)
            await abort(signal)
        await h.upload(1, [0]*8)
        assert await h.command(2, 0x97) == 0x97


@cocotb.test()
async def spi_delayed_miso(dut):
    from cocotb.triggers import FallingEdge, with_timeout

    h = Host(dut)
    await h.reset()
    await h.upload(0x8b, SPI)

    async def peripheral(reply, first_ns, subsequent_ns):
        for bit in range(7, -1, -1):
            await FallingEdge(dut.spi_cs_n if bit == 7 else dut.spi_sclk)
            await Timer(first_ns if bit == 7 else subsequent_ns, unit='ns')
            h.inputs = ((reply >> bit) & 1) << 2
            dut.uio_in.value = h.control | h.inputs

    for reply in (0xaa, 0x55):
        for first, later, want in (
            (90, 190, reply),
            # Miss the first capture aperture. Bit 7 retains its idle value.
            (115, 190, reply ^ 0x80),
            # Miss each later aperture. Bits 6..0 see the preceding wire bit.
            (90, 215, (reply & 0x80) | (reply >> 1)),
        ):
            h.inputs = (1 ^ (reply >> 7)) << 2
            for _ in range(3):
                await h.tick()
            source = cocotb.start_soon(peripheral(reply, first, later))
            got = await h.command(2, 0x3c)
            await with_timeout(source, 1, 'us')
            assert got == want, (reply, first, later, got, want)
            assert await h.command(3) == 8


def reverse_byte(value):
    return int(f'{value:08b}'[::-1], 2)


@cocotb.test()
async def uart_tx_frames(dut):
    h = Host(dut)
    await h.reset()
    await h.upload(0x11, bytes.fromhex('20 D2 40 D0 60 82 24 00'))
    h.inputs = 1  # Pull-up on released TX.
    for value in range(256):
        line = []

        def sample(_):
            assert h.oe in (0x10, 0x11)
            line.append(h.level(0) if h.oe & 1 else 1)

        await h.command(2, reverse_byte(value), sample)
        start = line.index(0)
        expected = [0] + [(value >> bit) & 1 for bit in range(8)]
        assert line[start:start+180] == [bit for bit in expected for _ in range(20)], value
        # SET drives the stop level for one clock before HALT releases TX.
        assert line[start+180:] == [1] and h.oe == 0x10, value
        for _ in range(20):
            await h.tick()
            assert h.oe == 0x10


@cocotb.test()
async def uart_rx_frames(dut):
    h = Host(dut)
    await h.reset()
    await h.upload(0, bytes.fromhex('A0 DC 60 D1 82 00 00 00'))
    for value in range(256):
        # The external UART and the 100 ns tile clock run independently.
        period_ns = (1960, 2000, 2040)[value % 3]
        start_ns = 801 + 2 * (value % 50)
        h.inputs = 1
        h.request(2, 0xa5)

        async def send_frame():
            await Timer(start_ns, unit='ns')
            for level in [0] + [(value >> bit) & 1 for bit in range(8)] + [1]:
                h.inputs = level
                dut.uio_in.value = h.control | level
                await Timer(period_ns, unit='ns')

        sender = cocotb.start_soon(send_frame())
        ack = False
        for cycle in range(220):
            await h.tick()
            assert h.oe == 0x10
            if h.level(4):
                if not ack:
                    elapsed_ns = (cycle+1) * 100 - start_ns
                    assert 8*period_ns <= elapsed_ns < 10*period_ns
                ack = True
                assert int(dut.uo_out.value) == reverse_byte(value), value
            else:
                assert not ack
        await sender
        assert ack, value
        await h.release()


@cocotb.test()
async def shift_register_74hc595(dut):
    h = Host(dut)
    await h.reset()
    await h.upload(7, bytes.fromhex('40 25 60 21 80 26 22 00'))
    for value in range(256):
        clocks = int(dut.hc595_clocks.value)
        latches = int(dut.hc595_latches.value)
        rises = []
        old_clock = 0

        def sample(t):
            nonlocal old_clock
            assert h.oe in (0x10, 0x17)
            clock = int(dut.hc595_pins.value[1])
            if clock and not old_clock:
                rises.append(t)
            old_clock = clock

        await h.command(2, value, sample, hold=3)
        assert len(rises) == 8 and all(b-a == 5 for a, b in zip(rises, rises[1:]))
        assert int(dut.hc595_clocks.value) == clocks + 8
        assert int(dut.hc595_latches.value) == latches + 1
        assert int(dut.hc595_output.value) == value, value
