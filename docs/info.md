## How it works

Nano PIO runs one eight-byte program on four pins. Each EXEC starts at address zero with an eight-bit shift register and a loop counter initialized to eight.

| Pins | Function |
| --- | --- |
| `ui_in[7:0]`, `uo_out[7:0]` | Host writes the payload and reads the reply. |
| `uio[7:6]`, `uio[5]`, `uio[4]` | Host drives command and REQ. Tile drives ACK. |
| `uio[3:0]` | P3 through P0. The tile drives masked pins during EXEC and releases them at HALT, fault, reset or deselection. |

Select `tt_um_bovi_nano_pio` and run the clock. Hold `rst_n` and REQ low for at least two rising edges, then release reset. Configure the host's `uio` drive mask as `E0`.

For each command, wait for ACK low, set command and payload, then raise REQ. Hold both buses stable until ACK rises. Read the reply, lower REQ and wait for ACK low.

| Command | Payload | Result |
| --- | --- | --- |
| 0 BEGIN | Initial P3..P0 levels in bits 7..4, output mask in bits 3..0 | Clear count and error. Reply zero. |
| 1 APPEND | One instruction | Load the next address and return status. Send eight words, including padding. |
| 2 EXEC | Initial shift-register byte | Run the loaded program. At HALT, return the final shift register. Repeat EXEC to reuse the image. |
| 3 STATUS | Ignored | Bit 7 is the sticky error. Bits 3..0 are the loaded count. A ready image reads `08` hex. |

A rejected EXEC or execution fault returns zero. Read STATUS to distinguish an error from valid zero data. Recover with BEGIN and reload. To abort a blocked WAIT, lower REQ, reset with the clock running, then reload.

### Instructions

Bits 7..5 select the opcode. Unused operand bits must be zero. Instructions take one clock unless they stall. Falling through address seven faults.

| Opcode | Operand | Action |
| --- | --- | --- |
| 0 HALT | Zero | End EXEC and raise ACK. |
| 1 SET | Level in bit 2, pin in bits 1..0 | Write the level to the pin latch. |
| 2 OUT | Pin in bits 1..0 | Write the shift register's MSB to the pin latch. |
| 3 SHIFT | Pin in bits 1..0 | Shift left and sample the synchronized input into bit 0. |
| 4 LOOP | Address in bits 2..0 | Decrement the counter and jump if still nonzero. Executing LOOP with an exhausted counter faults. |
| 5 WAIT | Level in bit 2, pin in bits 1..0 | Wait for the synchronized level. Hold an asynchronous trigger for at least three clocks. |
| 6 DELAY | Extra clocks in bits 4..0 | Spend 1–32 clocks on this instruction. |
| 7 | Any | Fault. |

## How to test

**Host check without a peripheral.** BEGIN with `00`, APPEND `00` eight times and expect counts `01` through `08`. EXEC with `A5` should return `A5`.

For each program below, send the BEGIN payload, APPEND each byte left to right, then issue EXEC. All bytes are hexadecimal.

| Program | BEGIN | Eight APPEND bytes | EXEC example |
| --- | --- | --- | --- |
| SPI mode 0 | `8B` | `23 41 24 62 20 81 27 00` | `A5` sends one byte MSB first and returns the peer's byte. |
| Triggered pulse | `08` | `A6 27 C2 23 00 00 00 00` | `53` waits for P2 high, pulses P3 for four clocks, then returns `53`. |
| UART TX | `11` | `20 D2 40 D0 60 82 24 00` | `69` transmits UART byte `96` on P0. |
| UART RX | `00` | `A0 DC 60 D1 82 00 00 00` | `00` arms P0. Incoming byte `96` returns `69`. |
| 74HC595 | `07` | `40 25 60 21 80 26 22 00` | `01` sets QA high, then a second EXEC with `80` sets only QH high. |

## External hardware

Use compatible logic levels and a shared ground. Bias released pins to the peripheral's required idle levels.

### Exchange a byte over SPI

P0 = SCLK, P1 = MOSI, P2 = MISO, P3 = active-low CS. Pull CS high and SCLK low. Each EXEC asserts CS for eight rising edges. SCLK runs at the tile clock divided by five (200 kHz at 1 MHz). At a 10 MHz tile clock, the routed macro allows 91.99 ns from CS falling for the first MISO bit and 191.95 ns from falling SCLK for later bits. Include chip I/O, board and peripheral delay in these budgets.

### Turn a trigger into a pulse

Drive P2 low before EXEC, then high to trigger. Pull P3 low and observe its 4 µs pulse at a 1 MHz tile clock. An already-high P2 satisfies WAIT.

### UART transmit and receive

Use a 192 kHz tile clock for 9,600 baud, 8N1 (20 clocks per bit). Reverse the byte's bit order in the host before TX or after RX. For TX, connect P0 to the peer's RX, pull P0 high, and leave one bit time after ACK before the next EXEC (105 µs at 9,600 baud). For RX, connect the peer's idle-high TX to P0 and arm EXEC before each start bit. Allow a gap to rearm between bytes. RX samples the data bits without checking the stop bit.

### Drive eight outputs with a 74HC595

P0 = SER, P1 = SRCLK, P2 = RCLK. Hold active-low OE low and SRCLR high. Pull data and clocks low when released. Eight rising SRCLK edges shift the payload MSB first, then one rising RCLK edge updates all eight outputs. The register holds that pattern after EXEC completes.
