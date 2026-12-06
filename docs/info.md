## How it works

Nano PIO runs an eight-byte program on four GPIO pins. Programs configure which pins to drive, set or wait for levels, shift one bit at a time, and control timing in core clock periods. An external host supplies the clock and uploads a program after reset. One EXEC request runs one transaction. The host can repeat it with another data byte or upload a different program.

### Host interface

Connect a controller to the tile's host interface and share ground with the peripheral. Pin names below are from the tile's point of view.

| Signal | Driven by | Use |
| --- | --- | --- |
| `ui_in[7:0]` | Host | Command payload |
| `uo_out[7:0]` | Tile | Reply byte, valid while ACK is high |
| `uio[7:6]` | Host | Command number, bit 7 is the most significant bit |
| `uio[5]` | Host | REQ |
| `uio[4]` | Tile | ACK |
| `uio[3:0]` | Program or peripheral | P3 through P0. A bit set in the program's drive mask makes that pin an output during EXEC. |

Select the tile and supply a continuous clock. Use 1 MHz for the SPI, pulse and shift-register examples. The 9,600-baud UART programs use a 192 kHz tile clock. Hold `rst_n` and REQ low through at least two rising clock edges, release `rst_n`, and leave REQ low until the first command. A microcontroller driving the shared bus should configure only `uio[7:5]` as host outputs (mask `E0` hex). Leave ACK and the four protocol pins as host inputs.

For **every command**, including each instruction byte:

1. Wait for ACK low. Set the command and payload with REQ low.
2. Raise REQ. Keep the command and payload stable until ACK rises.
3. Read the reply byte, then lower REQ. Wait for ACK to fall before issuing another command.

| Command | Payload | Reply and effect |
| --- | --- | --- |
| 0 BEGIN | Initial P3..P0 levels in the upper nibble, drive enables in the lower nibble | Zero. Clear prior program and sticky error. A one in the drive mask enables that output during EXEC. |
| 1 APPEND | One instruction | Status after the write. Load addresses 0 through 7 in order. |
| 2 EXEC | Initial shifter byte | At HALT, return the final shifter byte and release the four protocol pins. |
| 3 STATUS | Ignored | Bit 7 indicates a sticky error. Bits 3..0 give the loaded count, from 0 to 8. |

APPEND requires BEGIN. EXEC requires eight accepted words and a clear error flag. An extra APPEND, premature EXEC or invalid instruction sets the error flag. A failed EXEC returns zero. BEGIN clears the flag and starts a new image. WAIT has no timeout. To abort, lower REQ, assert reset for at least two rising clocks, and reload. Reset and deselection disable the drivers immediately. Keep the tile clock running during deselection to clear its state. While the protocol pins are released, the output latches return to the configured initial levels before the next EXEC enables the drivers. Supply external idle bias wherever a released pin needs a defined level.

### Instructions

Each instruction has a three-bit opcode in bits 7..5. All unused operand bits must be zero. Execution starts at address zero. Each instruction takes one clock unless it stalls. Falling through address seven sets an error.

| Opcode | Operand | Action |
| --- | --- | --- |
| 0 HALT | Zero | Release pins and acknowledge EXEC. |
| 1 SET | Level in bit 2, pin in bits 1..0 | Write the selected level. |
| 2 OUT | Pin in bits 1..0 | Write the current shifter MSB to the pin latch. |
| 3 SHIFT | Pin in bits 1..0 | Shift left and insert the synchronized input level at bit 0. |
| 4 LOOP | Target in bits 2..0 | Decrement the counter initialized to eight by EXEC. Jump if the result is nonzero. A subsequent LOOP with a depleted counter faults. |
| 5 WAIT | Level in bit 2, pin in bits 1..0 | Wait until the synchronized input equals the level. Hold asynchronous stimuli for at least three clocks. |
| 6 DELAY | Extra clocks, 0..31 | Consume one plus the operand in clocks. |
| 7 Reserved | Any | Set the sticky error and release the pins. |

## How to test

### Check the host without a peripheral

All bytes below are hexadecimal. Send BEGIN with payload `00`. APPEND eight `00` words (HALT), then EXEC with `A5`. All protocol pins stay released and the tile returns `A5`. Send EXEC again with `5A` to get `5A` from the same program.

| Command | Payload | Expected reply |
| --- | --- | --- |
| BEGIN (`00`) | `00` | `00` |
| APPEND (`01`), eight separate commands | `00` each time | `01 02 03 04 05 06 07 08`, in order |
| STATUS (`03`) | `00` | `08` |
| EXEC (`02`) | `A5`, then `5A` in a second command | `A5`, then `5A` |

### Exchange a byte over SPI

Connect P0 to SCLK, P1 to the peripheral's MOSI input, P2 to its MISO output and P3 to active-low CS. Pull CS high and SCLK low so that both have defined levels between transfers. Configure the peer for mode 0, MSB first.

| Command | Payload | Expected reply |
| --- | --- | --- |
| BEGIN | `8B` | `00` |
| APPEND, one byte per command | `23 41 24 62 20 81 27 00` | Counts `01` through `08` |
| STATUS | `00` | `08` |
| EXEC | `A5` | The byte supplied by the peripheral, e.g. `3C` |

The upper nibble of `8B` parks CS high. The lower nibble enables P3, P1 and P0. The program asserts CS, presents one MOSI bit, raises SCLK, shifts in MISO, lowers SCLK and loops. After eight bits it raises CS and halts. Expect one CS pulse enclosing eight rising SCLK edges. The high time is two core clocks and the low time between bits is three. A 1 MHz core produces 200 kHz SCLK. A second EXEC starts a new CS pulse.

For a bench check without an active peer, disconnect the peripheral and pull P2 low or high using the board's logic supply. The received byte should be `00` or `FF` respectively. If EXEC returns zero, a STATUS reply of `08` confirms a valid transfer. A reply of `88` indicates an execution fault.

The input synchronizer samples MISO before rising SCLK. At a 10 MHz core clock the routed macro allows approximately 92 ns from CS falling for the first bit and 192 ns from the preceding falling SCLK for later bits. Include tile-to-pad routing, chip I/O, board delay and the peripheral's response in that budget.

### Turn a trigger into a pulse

Disconnect the SPI peripheral, connect a digital trigger to P2 and observe P3 with a logic analyzer. Use a pull-down on P3 so its idle level is low. Hold P2 low while issuing the commands below.

| Command | Payload | Expected reply |
| --- | --- | --- |
| BEGIN | `08` | `00` |
| APPEND, one byte per command | `A6 27 C2 23 00 00 00 00` | Counts `01` through `08` |
| EXEC | `53` | `53` after the trigger and pulse |

While EXEC is pending, raise P2 and keep it high for at least three core clocks. WAIT tests the synchronized level. If P2 is already high, execution can proceed immediately after synchronization. P3 rises for four core clocks (4 µs at 1 MHz), then falls, and ACK rises at HALT. Lower P2 before starting the next EXEC if you want it to wait again.

### UART transmit and receive

Use a **192 kHz tile clock** and configure the peer for **9,600 baud, 8N1** (eight data bits, no parity, one stop bit). Each bit lasts 20 tile clocks. TX and RX are separate programs. Both use P0 at board-compatible logic levels and share ground with the peer. The iCEstick harness uses a fixed 1 MHz tile clock, which gives 50,000 baud with these images. Its 115,200-baud management UART is a separate connection.

| Program | BEGIN payload | APPEND these eight bytes in order | EXEC example |
| --- | --- | --- | --- |
| UART TX | `11` | `20 D2 40 D0 60 82 24 00` | Send `69` to transmit the UART byte `96` |
| UART RX | `00` | `A0 DC 60 D1 82 00 00 00` | Send `00` to arm RX. An incoming `96` gives the raw reply `69` |

After the eight APPEND commands, STATUS should return `08`. UART sends bit 0 first. Nano PIO shifts left, so the host reverses the eight bits of the TX payload before EXEC, or reverses the returned RX byte after EXEC. For example, `96` hex is binary `10010110`. Reversing it gives `01101001` (`69` hex).

**Transmit.** Connect P0 to the peer's RX input and pull P0 high so the line stays idle when HALT releases it. EXEC drives the start bit low, sends eight data bits and raises P0 for the stop bit. ACK signals completion. Wait at least one bit time after ACK before the next EXEC (105 µs at 9,600 baud is sufficient). The EXEC reply can be discarded.

**Receive.** Connect the peer's TX output to P0 and start with the line idle high. Issue EXEC **before** the peer sends its start bit. The program waits for a low level, samples the first data bit about 1½ bit times later, then samples every 20 clocks. Read the reply at ACK and rearm with another EXEC for the next frame. Allow a gap between frames for the host handshake. RX reports the eight data bits without checking the stop bit.

### Drive eight outputs with a 74HC595

Connect P0 to serial data (SER), P1 to the shift clock (SRCLK), and P2 to the storage-register clock (RCLK). Hold the active-low output enable (OE) low and shift-register clear (SRCLR) high. Share ground, use compatible logic levels and pull the data and clock inputs low so they have defined levels when HALT releases the pins. [TI SN74HC595 datasheet](https://www.ti.com/lit/ds/symlink/sn74hc595.pdf)

| Command | Payload | Expected result |
| --- | --- | --- |
| BEGIN | `07` | Reply `00`. P0, P1 and P2 start low on EXEC. |
| APPEND, one byte per command | `40 25 60 21 80 26 22 00` | Counts `01` through `08` |
| EXEC | `01` | QA goes high and QB through QH go low at the latch edge. |
| EXEC again | `80` | QH goes high and QA through QG go low. |

Each EXEC shifts the payload MSB first on eight rising P1 edges, then pulses P2 once to update all eight outputs together. At a 1 MHz tile clock, rising shift-clock edges are 5 µs apart. Send the desired output byte directly. The 74HC595 holds the pattern after EXEC completes, and the host can discard the EXEC reply.

All three program images above were checked for every byte value in RTL simulation. Physical bench measurements in this repository cover the SPI and triggered-pulse programs.

### Recover from an unexpected result

- **APPEND count or STATUS has bit 7 set.** Start again with BEGIN and send all eight words. For example, `87` means a sticky error with seven words loaded.
- **ACK stays low.** Check tile selection, running clock, reset release and REQ. For the trigger program, also check P2. To abort a blocked WAIT, lower REQ, assert reset for at least two rising clocks, release reset and reload.
- **MISO reads the previous bit.** Check when the peer first drives MISO relative to CS and the falling SCLK edges. Try a slower core clock.

## External hardware

Use a host that can access the Tiny Tapeout digital interface. Use a mode-0 SPI peripheral for the SPI example, with an idle-high pull on chip select and idle-low pull on SCLK. For the trigger example, connect a digital trigger to P2, a pull-down to P3 and an oscilloscope or logic analyzer to P3. Use logic levels compatible with your demo board.
