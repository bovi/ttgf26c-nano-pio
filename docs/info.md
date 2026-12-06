## How it works

Nano PIO runs an eight-byte program on four GPIO pins. Programs configure which pins to drive, set or wait for levels, shift one bit at a time, and control timing in core clock periods. An external host supplies the clock and uploads a program after reset. One EXEC request runs one transaction. The host can repeat it with another data byte or upload a different program.

### Host interface

Use ui[7:0] for the payload and uo[7:0] for the reply. The four protocol pins are uio[3:0], numbered P0 to P3. The tile drives ACK on uio[4]. The host drives REQ on uio[5] and the command number on uio[7:6].

Hold REQ low through reset. Set command and payload, raise REQ, and keep them stable until ACK rises. Read the reply, lower REQ and wait for ACK to fall before issuing another command.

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

**SPI mode 0.** Connect P0 to SCLK, P1 to MOSI, P2 to MISO and P3 to active-low chip select. BEGIN with hex `8B`, then APPEND `23 41 24 62 20 81 27 00`, one byte per command. EXEC with `A5`. A peripheral replying `3C` should observe `A5` MSB first on eight rising SCLK edges. The host should read `3C` at ACK. SCLK is high for two core periods and low for three between bits. At a 10 MHz core clock the first MISO bit must reach the tile input within approximately 92 ns of CS falling. Later bits have approximately 192 ns from the preceding falling SCLK. These are routed macro budgets for the complete round trip. Allow for Tiny Tapeout routing, chip I/O, board delay and peripheral response when choosing a device or a slower clock. The two-FPGA bench uses a 1 MHz core clock and a 200 kHz SCLK.

**Trigger to pulse.** BEGIN with hex `08`, then APPEND `A6 27 C2 23 00 00 00 00`. Hold P2 low and send EXEC with `53`. ACK stays low until P2 goes high and P3 emits a pulse four core clocks wide. The reply is `53`. At a 1 MHz core clock the pulse lasts 4 µs.

## External hardware

Use a host that can access the Tiny Tapeout digital interface. Use a mode-0 SPI peripheral for the SPI example, with an idle-high pull on chip select and idle-low pull on SCLK. For the trigger example, connect a digital trigger to P2, a pull-down to P3 and an oscilloscope or logic analyzer to P3. Use logic levels compatible with your demo board.
