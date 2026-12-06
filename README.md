# Nano PIO

Nano PIO is a four-pin programmable I/O peripheral for a single GF180 Tiny Tapeout tile. A host writes eight instruction bytes and starts a transaction with one byte of data. One program exchanges that byte over SPI. Another waits for a sensor input and emits a timed pulse. Both run on the same circuit.

- [Pinout, bytecode and example transactions](docs/info.md)
- [Two-iCEstick integration bench and Susi setup](fpga/README.md)
- [Qualification results](docs/qualification/README.md)
- [RTL and gate-level tests](test/README.md)
