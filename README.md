# Nano PIO

Nano PIO turns four GPIO pins into a programmable peripheral on one GF180 Tiny Tapeout tile. Upload eight instruction bytes, then send a data byte to run the program. The SPI example exchanges one byte per chip select. A second program uses the same pins to turn a sensor trigger into a four-clock pulse.

## Try it in simulation

From the repository root on Linux, with Python 3.11 or later, Make and Icarus Verilog installed:

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r test/requirements.txt
make -C test
```

Look for `TESTS=7 PASS=7 FAIL=0`. To inspect a transfer, run `gtkwave test/tb.fst test/tb.gtkw` from the repository root, or open `test/tb.fst` in Surfer. The testbench exposes `tb.spi_cs_n` and `tb.spi_sclk`. MOSI is `tb.uio_out[1]` and the peripheral drives MISO on `tb.uio_in[2]`.

## Use the tile

1. Select `tt_um_bovi_nano_pio`, start a 1 MHz clock, and hold reset low with REQ low for at least two rising edges. Release reset.
2. Check the host connection with the **host check without a peripheral** in the datasheet. It loads a HALT program and returns the byte you send. A successful EXEC with `A5` returns `A5`.
3. Upload the SPI program. Connect P0 to SCLK, P1 to MOSI, P2 to MISO and P3 to active-low CS. With a peer returning `3C`, sending `A5` produces eight 200 kHz clocks and returns `3C`. Each additional EXEC transfers another byte.
4. To try the pulse program, disconnect the SPI peripheral and upload the second image. At the same 1 MHz clock, a high level on P2 triggers a 4 µs pulse on P3.

For serial communication, load the [UART transmit or receive program](docs/info.md#uart-transmit-and-receive). To drive eight parallel outputs with three pins, load the [74HC595 program](docs/info.md#drive-eight-outputs-with-a-74hc595).

The [datasheet](docs/info.md) gives the host wiring, handshake, complete command sequences, bytecode and fault recovery. The [two-iCEstick guide](fpga/README.md) covers the FPGA build and its USB-UART interface.

## Verification and layout

- [Tests and formal properties](test/README.md)
- [Qualification report and captured waveforms](docs/qualification/README.md)
- [SPI peripheral timing budget](docs/qualification/spi-timing.md)
- [Interactive layout viewer](https://bovi.github.io/ttgf26c-nano-pio/)
