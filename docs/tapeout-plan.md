# Nano PIO tapeout plan

This is the original design proposal. For the implemented bytecode and pin assignments, see the [Nano PIO datasheet](info.md). The [qualification report](qualification/README.md) records the final measurements.

Build a four-pin, RAM-programmable I/O sequencer for one GF180 tile. On the bench, load an eight-byte program, exchange a byte with an SPI peripheral, then load a different program that turns an external trigger into a precisely timed pulse. Switching jobs requires only a program upload. Both examples run on the same silicon and are small enough to check with a logic analyzer.

## Starting point and scope

Commit `81a4a3a` contains the GF template, example adder, and its cocotb test. The manifest already selects one tile. The GDS workflow selects `gf180mcuD` and the TTGF26c actions. The settings below are proposed targets. Area, pin timing, and maximum frequency require physical implementation.

Use one state machine, eight 8-bit instruction words, a three-bit program counter, an eight-bit duplex shift register, a fixed eight-pass loop, and a small delay counter. A host loads a complete program and starts one transaction per request. Budget 64 storage bits for instructions alone. Synthesize the control and pin routing with the program store in the first area trial. Use an initial 10 MHz core target (100 ns). Keep the v1 interface byte-oriented with fixed pin directions per program.

Daniel’s Open PIO already has four contexts, a management UART, and a 256-word store on an 8×4 IHP target. Its SPI peer and captured waveforms are useful independent references for bit order, edge polarity and chip select. Nano PIO gets its own compact bytecode and parallel loader. Its contribution is a small, measurable GPIO engine. Tiny PIO and nanoPIO have both appeared on earlier shuttles. [Open PIO](https://github.com/bovi/open-pio) · [SPI bench](https://github.com/bovi/open-pio/blob/main/fpga/protocol-peer/resident_spi.py) · [Prior Tiny PIO](https://tinytapeout.com/chips/ttsky26a/tt_um_LinusSkucas_pio) · [Prior nanoPIO](https://tinytapeout.com/chips/ttihp26b/tt_um_catalinlazar_nanopio)

## Pin and host contract

| Pins | Role |
| --- | --- |
| `ui[7:0]` | Host command payload |
| `uo[7:0]` | Reply byte, valid when ACK is high |
| `uio[3:0]` | Protocol pins P3 through P0, each with an output latch and configurable drive enable |
| `uio[4]` | ACK, driven by the tile while selected and out of reset |
| `uio[5]` | REQ, driven by host |
| `uio[7:6]` | Two-bit command, driven by host |

The host holds REQ low through reset. For each command it sets the command and payload, raises REQ, holds both buses stable until ACK rises, reads the reply, lowers REQ and waits for ACK to fall. Synchronize REQ through two flip-flops and capture the stable buses once per request. Keep the reply stable through ACK. A held request executes once. Synchronize each protocol input separately. A WAIT sees a synchronized level, so specify at least three core clocks for an asynchronous stimulus intended to be observed.

| Command | Effect and reply |
| --- | --- |
| 00 BEGIN | Release the protocol pads, invalidate the old program, clear error and word count. Save payload bits 7–4 as initial pad levels and bits 3–0 as the drive mask. Reply zero. |
| 01 APPEND | Append one instruction in order. Accept up to eight. An extra write sets sticky error and leaves the image intact. Reply with status. |
| 10 EXEC | Accept only when eight words are loaded and the sticky error bit is zero. Load the payload into the shifter, apply initial levels and drive mask, initialize the loop counter to eight and start at address zero. At HALT latch the shift register as the reply, release protocol pads, and raise ACK. The program can run repeatedly with different payloads. |
| 11 STATUS | Return sticky error in bit 7 and loaded word count (0–8) in bits 3–0. Bits 6–4 read zero. |

After reset require BEGIN before APPEND or EXEC. A rejected command or execution fault sets sticky error and returns a zero reply for EXEC; read STATUS to distinguish a fault from valid zero data. BEGIN recovers from any completed fault. If a WAIT blocks, reset with REQ low, then reload. Reset and deselection immediately disable all pad drivers. Clear execution and load validity on reset or a clocked deselection; the host resets and reloads after reselecting or powering the project. During loading and between executions, external pulls define the peripheral idle levels.

## Proposed instruction encoding

The top three bits select the operation. Every nonzero reserved operand bit causes an execution fault. Execution starts on the clock after EXEC initializes the machine. Each ordinary instruction takes one core clock. Advancing past word 7 without HALT or a taken branch faults and releases the pads.

| Opcode | Operand in bits 4–0 | Action |
| --- | --- | --- |
| 000 HALT | Zero | Finish the transaction. |
| 001 SET | Level in bit 2, pin in bits 1–0 | Write a constant to a pin latch. |
| 010 OUT | Pin in bits 1–0 | Copy the current shifter MSB to a pin latch. |
| 011 SHIFT | Pin in bits 1–0 | Shift left by one and sample the synchronized pin into bit 0. |
| 100 LOOP | Target in bits 2–0 | Decrement the remaining passes. Branch while the result is nonzero. Use one LOOP per execution. A LOOP reached with zero remaining faults. |
| 101 WAIT | Level in bit 2, pin in bits 1–0 | Stay on this instruction until the synchronized input equals the requested level. |
| 110 DELAY | Extra clocks in bits 4–0 | Advance after 1 + operand clocks in total. |
| 111 | Any | Fault and release the pins. |

### Acceptance programs

**SPI mode 0, one full-duplex byte per chip select.** Wire P0=SCLK, P1=MOSI, P2=MISO and P3=CS#. Use BEGIN payload `8B` hex. Fit an idle-high pull on CS# and idle-low pull on SCLK. The peer samples MOSI on rising SCLK and changes MISO after falling SCLK, with the first MISO bit valid after CS# assertion. Masking P2 as input prevents the tile driving the return wire.

| Address | Byte (hex) | Operation |
| --- | --- | --- |
| 0 | 23 | SET P3 low |
| 1 | 41 | OUT P1 |
| 2 | 24 | SET P0 high |
| 3 | 62 | SHIFT P2 |
| 4 | 20 | SET P0 low |
| 5 | 81 | LOOP to 1 |
| 6 | 27 | SET P3 high |
| 7 | 00 | HALT |

With the target 10 MHz clock, consecutive rising SCLK edges are five clocks apart (2 MHz), with two clocks high and three low. Check the receive timing budget through the pad, peripheral, return path and synchronizer before publishing a supported SPI speed. At a slower demo clock, the same binary runs unchanged. Send `A5`, have the peer independently return `3C`, and require eight rising edges under one CS# and reply `3C`. Distinct TX and RX bytes expose false passes from loopback.

**Wait for a sensor and pulse an output.** Use P2 as trigger and P3 as output with BEGIN payload `08` hex and an external pull-down on P3. Upload `A6 27 C2 23 00 00 00 00` hex. This waits for P2 high, drives P3 high, delays for three clocks, then drives P3 low and halts. The measured high pulse must last four core periods, from the rising SET edge to the falling SET edge. Hold P2 low for an arbitrary interval first and confirm P3 stays low. An already-high P2 should satisfy WAIT immediately once synchronized.

## Implementation and tapeout sequence

1. **Freeze behavior.** Write a small independent instruction model and encode both examples. Use it to generate expected pin transitions and replies, including reset, stalls and faults. Document the host sequence in a demo-board driver.
2. **Build and size the RTL.** Introduce `tt_um_bovi_nano_pio` in `src/project.v`, update `info.yaml`, `test/tb.v` and the source lists, and align the manifest clock and `src/config.json` period. Keep the instruction array unreset and gate execution on eight accepted writes. Run GF180 synthesis and placement early. Record cell area, utilization and congestion. If the design does not route in one tile, first trim delay range or hardwire the shifter pins, then rerun both acceptance programs with the revised encoding.
3. **Verify at the pins.** Replace the adder test. Exercise all 256 transmit bytes against independently generated replies, repeated EXEC, reprogramming without reset, long REQ, partial and overflowing uploads, invalid opcodes, WAIT timeout recovery, reset during transfer and deselection while driving. Check output enables on every cycle. Run the same host transactions against the gate-level netlist. Use a two-board FPGA setup to measure SCLK edges, CS# timing, return data and trigger pulse width.
4. **Qualify the release.** Run the repository's RTL, docs and GDS workflows on one commit. Inspect routed setup and hold at the configured corners, physical verification including DRC/LVS, official precheck and GL results. Publish the exact program bytes, wiring, measured timing limits, GDS run and commit in the datasheet. Packaged-silicon bring-up starts with a slow clock and the two acceptance programs.

The public TTGF26c endpoint reported zero available tiles and a deadline of 7 December 2026 at 20:00 UTC when this plan was prepared. A GF26c submission depends on an existing reservation or a reopened tile. The same plan can target a later GF180 run after updating its action references and rerunning qualification. [Shuttle status](https://app.tinytapeout.com/api/shuttles/ttgf26c)
