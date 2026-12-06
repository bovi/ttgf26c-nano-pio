# Pin-level tests

Install Icarus Verilog, Make and the Python packages in `requirements.txt`. Run these commands from this directory with the Python environment active.

```sh
make
```

For gate-level verification set `PDK_ROOT` to the directory containing `gf180mcuD` and copy the routed, powered netlist into the test directory. For example, after the local qualification run:

```sh
cp ../runs/qualified/final/pnl/tt_um_bovi_nano_pio.pnl.v gate_level_netlist.v
make GATES=yes
```

Both simulations run the same seven cocotb tests at a 100 ns period. Gate simulation uses the routed netlist and the GF180 functional models.

| Test | What it checks |
| --- | --- |
| SPI byte sweep | Every TX/RX byte, wire bit order, CS, pulse widths, direction and ACK |
| Delayed SPI replies | A pin-triggered peer returns alternating data. At 10 MHz, early data succeeds and deliberately late data produces the predicted stale bit for both polarities. |
| Pulse and fault recovery | WAIT, pulse width, illegal operands, overflow, fault replies and reset |
| Pad handoff | Pin data is parked before drive enable on repeated EXEC and after reprogramming |
| Instruction model | A separate interpreter predicts the driven pins each cycle and the final ACK, reply and fault. It checks all 256 instruction bytes, all 256 initial-level/mask combinations, 128 fixed-seed mixed programs, address-seven stalls and branches, and a 1,545-cycle execution. |
| REQ phasing | Requests on either side of the sampling edge, plus changing payload and command during a held ACK |
| Interruption | Reset and deselection during APPEND, at each of 50 offsets across an SPI EXEC, while holding ACK, and during WAIT and DELAY. Checks immediate pad release, image invalidation and successful reload. |

## Formal properties

Run the following from this directory with Yosys installed. The proof also runs in the RTL CI workflow.

```sh
cd formal && yosys -s pads.ys
```

The harness exposes four internal state signals to the proof and reconstructs command acceptance from the physical input history. Temporal induction checks arbitrary program words and host pin values. It proves pad ownership and handoff, that execution requires a complete image with a clear fault, word count and APPEND behavior, sticky fault retention until BEGIN or reset, STATUS replies, and reply stability under a held request. State-dependent claims start after a sampled reset or deselection. WAIT can intentionally block forever. External timing, analog metastability and packaged-silicon behavior require separate characterization.
