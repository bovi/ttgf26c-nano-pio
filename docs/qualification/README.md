# Nano PIO qualification · 7 December 2026

The same tile RTL was synthesized into the target iCEstick and the routed GF180 macro. The FPGA bench exercised the physical wires at a 1 MHz tile clock. The ASIC 10 MHz result comes from post-route static timing. Packaged silicon and peripheral-specific pad timing remain to be measured.

## Two independent FPGAs

A new Debian 13 Susi VM built both HX1K images, programmed the boards and ran the integration test. Board A ran Nano PIO. Board B ran the existing Open PIO instrument and timestamped both data lines, SCLK and CS using its own 12 MHz oscillator. Each row was a new EXEC against the same SPI upload.

| Transmitted and captured on MOSI | Supplied on MISO and returned to host | SCLK pulses under CS |
| --- | --- | --- |
| A5 | 3C | 8 |
| 00 | FF | 8 |
| FF | 00 | 8 |
| 69 | 96 | 8 |

The peer also checked 256 consecutive transactions, with RX = (73 × TX + 37) modulo 256. Across this sweep it measured 24–25 ticks high and 35–36 ticks low, within one independent sample of the expected 2 µs high and 3 µs low at 200 kHz. For the second upload, the peer held the trigger low for 485 ticks after the target started driving. It then raised P2 and recorded a 48-tick (4 µs) pulse on P3. The host received its original byte, 53 hex. The bench also checked a ninth APPEND, rejected EXEC and BEGIN recovery. Both original flash sectors were restored and verified. [Raw board-B capture](icestick.json) · [Reproduction instructions](../../fpga/README.md)

## RTL review and hardening

A regression on the previous RTL reproduced all four pad latches still high immediately before EXEC enabled four outputs configured to start low. The old design updated data and drive enable on the same edge, exposing the peripheral to relative propagation delay. The revised design parks the latch values during the idle handshake. The test checks the edge before drive enable across repeated transactions and uploads. The bench measurement resolves edges to one 12 MHz sample. It cannot measure sub-cycle pad transients.

Review of the routed netlist confirmed a two-flop path for each of the four GPIO inputs and a two-stage REQ path with a selection gate between stages. Command and payload travel as a bundled bus and must remain stable through ACK. Clocked reset invalidates the unreset program store through its word count. A legal WAIT can hold pins indefinitely, so abort and reload use the documented reset sequence.

Yosys 0.52 discharged the interface and loader properties by temporal induction at length three. The same seven pin-level tests ran against RTL and routed gates. In separate copies of the RTL, the regressions detected all five injected changes covering ignored reserved operands, sampling WAIT from the first synchronizer stage, truncating DELAY to four bits, moving the end of the program to address six, and servicing a held REQ twice. [Verification scope and commands](../../test/README.md)

[SPI return timing and its board-level interpretation](spi-timing.md)

## ASIC

LibreLane 3.0.14 routed the design against the TT 1×1 GF180MCU-D template using the seven-track 3.3 V standard-cell library. The flow used the repository config and the GF180 template, layer and supply settings from the local Tiny Tapeout support tools. The clock target was 100 ns. Post-route checks covered nine combinations of parasitic and process/voltage/temperature corners.

| Check | Result |
| --- | --- |
| Tile dimensions | 346.64 × 160.72 µm |
| Synthesized standard-cell area | 15,526.65 µm² |
| Reported post-route instance utilization | 46.80% |
| Worst setup slack | +45.379 ns |
| Worst hold slack | +0.187 ns |
| Setup, hold, maximum slew and maximum capacitance violations | 0 |
| Routing DRC, Magic DRC, antenna and Netgen LVS errors | 0 |
| Tiny Tapeout precheck | All 13 checks passed, including KLayout GF180 DRC |
| RTL and routed functional simulation | Seven cocotb tests passed in each, including differential instruction checks and interruption tests |

The final GDS and powered netlist are in the local `runs/qualified/final/` directory. The repository's GDS workflow can regenerate the layout from source. [Final flow metrics](metrics.json) · [Tiny Tapeout precheck report](precheck.md)

| Qualified input or artifact | SHA-256 |
| --- | --- |
| Tile RTL | `1fbeecf95baf1551bd05ea711b7c6e65f5deb2fd001be7d9d63f700eecec76b5` |
| GF180 config | `61481dbd1f217809e98571740b2465d48466a6d0e02951fc59e2cf8f4e38e119` |
| Target FPGA image | `4977777337e0f972edbca9e47acf0e210607fb4f758d9adc5b516233f07319ed` |
| Instrument FPGA image | `63eff9b1350d23b3600de4b37edaac02b72327f7c3834f1c09322907ca5b40d6` |
| Final GDS | `73ebaaff99d123da746139b4a6663eaf57c5ba909ad26403574fe8a0ca162099` |
