# Two-iCEstick integration bench

Board A contains the tile RTL, a 12-to-1 MHz clock divider and a two-byte UART bridge. A host writes one command byte and one payload byte at 115200 baud, then reads one reply byte. The bridge holds REQ through ACK and returns the reply once ACK falls. The four tile drive enables control the actual FPGA pad drivers.

Board B runs the existing Open PIO protocol peer. Its independent 12 MHz oscillator timestamps pin changes. The test captures four example SPI exchanges, then executes all 256 transmit bytes against independently generated receive bytes on the same program upload. It checks both data lines and clock widths for each transfer, then tests six programmed MISO delays against the input capture deadlines. It finally uploads a triggered pulse program without reconfiguring either FPGA. The peer has pull-ups. During the pulse test it detects P3 going low when the target starts driving, holds P2 low for a further 480 instrument ticks, then raises it. The capture also shows the passive pull-up taking P3 high after HALT.

Use the existing Open PIO harness. Join matching J2.1 through J2.4 on the two boards through the harness's 330 Ω series resistors. These are P0/SCLK, P1/MOSI, P2/MISO and P3/CS respectively. Use the shared harness ground and separate USB supplies. The target constraints and UART are adapted from FlipJump. [Harness drawings](https://github.com/bovi/open-pio/tree/69ef73a528252a0d3a62e3c906aedcc9eb7cb1c3/fpga/harness/wiring) · [FlipJump UART](https://github.com/bovi/ttgf26c-oisc-cpu/blob/865d4f11ec81c74001b4ad4cd30fae758420704c/fpga/target.v)

## Prepare the guest

From the checkout root, stage the peer from an existing Open PIO clone. Set the path to that clone before running the commands.

```bash
open_pio=../../open-pio
mkdir -p fpga/build/open-pio
git -C "$open_pio" archive 69ef73a528252a0d3a62e3c906aedcc9eb7cb1c3 \
    fpga/protocol-peer fpga/harness/board.pcf tools/{pio,check_pins}.py src/open_pio_management.v \
    | tar -x -C fpga/build/open-pio
```

On a fresh host run `susi create` in this checkout. With the VM stopped, attach the two devices identified by `susi usb devices --json` using `susi usb add --device ID`. For devices registered to another stopped project, record the original owner and remove its assignment first. Run `susi start --wait` and `susi ssh`. Install the following packages once inside the Debian guest.

```bash
sudo apt-get update
sudo apt-get install -y make yosys nextpnr-ice40 fpga-icestorm fpga-icestorm-chipdb usbutils python3-serial python3-yaml
cd /workspace
make -C fpga
lsusb -t
lsusb -d 0403:6010
ls -l /dev/serial/by-path/
```

## Run the physical test

Match each guest bus/device to the UART on interface 1 of the same FTDI device. This example uses the addresses and UARTs from the qualification run. Device numbers may change each time the VM starts.

```bash
cd /workspace
sudo -H fpga/bench.sh d:001/002 /dev/ttyUSB1 d:001/003 /dev/ttyUSB3 > /tmp/nano-pio-trace.json
```

The script saves and verifies both original 64 KiB flash sectors in the guest before programming, flashes both boards, runs the tests, and restores and verifies both originals on exit. It prints the backup directory on stderr. A successful run writes the edge timestamps and measured widths as JSON. On the host, stop the VM with `susi stop` and return borrowed devices to their original owner.

## Send your own program over UART

With the Nano PIO target image running on board A, open its interface-1 UART at 115200 baud, 8N1. The bridge takes two **binary bytes** per command and sends a one-byte reply. Wait for that reply before writing the next pair. The automatic bench restores the original flash after its run, so use this example while the target image is loaded. Board B is optional for this host-only check.

Run this Python example in the guest with pyserial installed. Set the port to the UART identified for board A.

```python
import serial

with serial.Serial("/dev/ttyUSB1", 115200, timeout=1) as port:
    def command(op, payload):
        port.write(bytes([op, payload]))
        reply = port.read(1)
        if not reply:
            raise TimeoutError("No reply from the target UART")
        return reply[0]

    print(command(0, 0))                        # BEGIN returns 0
    print([command(1, 0) for _ in range(8)])    # APPEND returns 1 through 8
    print(command(3, 0))                        # STATUS returns 8
    print(hex(command(2, 0xA5)))                # EXEC returns 0xa5
```

For SPI or a triggered pulse, substitute the BEGIN value and eight instruction bytes from the [datasheet](../docs/info.md). A UART timeout leaves a waiting EXEC active. Supply the expected trigger or restart the FPGA target before sending another command.
