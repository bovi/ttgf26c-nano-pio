# Two-iCEstick bench

Board A runs Nano PIO at 1 MHz. Board B drives and timestamps SPI, trigger and UART signals at 12 MHz. The UART bench checks 50,000 baud TX and exercises RX with 235, 240 and 245 peer clocks per bit. Connect matching J2.1–J2.4 through 330 Ω resistors (P0–P3), share ground and keep the USB supplies separate. [Harness wiring](https://github.com/bovi/open-pio/tree/69ef73a528252a0d3a62e3c906aedcc9eb7cb1c3/fpga/harness/wiring)

From the checkout root, stage the instrument from a local Open PIO clone:

```bash
open_pio=../../open-pio
mkdir -p fpga/build/open-pio
git -C "$open_pio" archive 69ef73a528252a0d3a62e3c906aedcc9eb7cb1c3 \
    fpga/protocol-peer fpga/harness/board.pcf tools/{pio,check_pins}.py src/open_pio_management.v \
    | tar -x -C fpga/build/open-pio
```

Create the Debian VM with `susi create`. While stopped, attach both iCEsticks with `susi usb add --device ID` using IDs from `susi usb devices --json`. Start it with `susi start --wait`, enter with `susi ssh`, then run:

```bash
sudo apt-get update
sudo apt-get install -y make yosys nextpnr-ice40 fpga-icestorm fpga-icestorm-chipdb usbutils python3-serial python3-yaml
cd /workspace
make -C fpga
lsusb -t
ls -l /dev/serial/by-path/
```

Pair each programmer with **interface 1 on the same FTDI device**. Substitute the guest addresses below. The script backs up both flash sectors, runs the tests, writes JSON edge captures and restores and verifies the original images.

```bash
sudo -H fpga/bench.sh d:001/002 /dev/ttyUSB1 d:001/003 /dev/ttyUSB3 > /tmp/nano-pio-trace.json
```

Stop the VM with `susi stop` and return borrowed USB assignments to their owner.

## Send your own program over UART

With the target image loaded on board A, send two binary bytes (command, payload) at 115200 baud, 8N1. Read one reply before sending another pair. For a host check, send `00 00` once, `01 00` eight times, then `02 A5`. Expect zero, counts 1–8, then `A5`. The [program table](../docs/info.md#how-to-test) gives the other payloads. The fixed 1 MHz tile clock gives the UART programs 50,000 baud on P0.
