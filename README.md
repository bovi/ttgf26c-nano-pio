# Nano PIO

A four-pin programmable I/O engine for one GF180 Tiny Tapeout tile. A host loads eight instruction bytes and starts one transaction per EXEC. The [datasheet](docs/info.md) gives the pinout, instruction set and ready-to-load programs for SPI, triggered pulses, UART TX/RX and the 74HC595.

The ASIC closes timing at 10 MHz. SPI and pulse generation also run on a two-iCEstick bench with a 1 MHz tile clock. [Layout viewer](https://bovi.github.io/ttgf26c-nano-pio/) · [FPGA bench](fpga/README.md) · [CI builds and artifacts](https://github.com/bovi/ttgf26c-nano-pio/actions)

## Simulate

From the repository root with Python 3.11+, Make and Icarus Verilog:

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install -r test/requirements.txt
make -C test
```

View the waveform with `gtkwave test/tb.fst test/tb.gtkw`. [Formal, gate-level and timing checks](test/README.md)
