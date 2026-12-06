# Verification

Run `make -C test` for RTL simulation and `(cd test/formal && yosys -s pads.ys)` to prove pad ownership, host handshakes and execution progress. An unsatisfied WAIT can stall indefinitely. Every other running step advances toward HALT or fault. The simulation covers every byte for SPI, UART TX/RX and a 74HC595 peripheral model, plus trigger pulses, instruction decoding, faults and reset recovery.

**Gate-level simulation.** Set `PDK_ROOT` to the directory containing `gf180mcuD`. Copy the routed `final/pnl/tt_um_bovi_nano_pio.pnl.v` to `test/gate_level_netlist.v`, then run `make -C test GATES=yes`.

**SPI timing.** In the GF180 LibreLane environment, set `run` to a completed GDS run. From the repository root:

```bash
out=$(mktemp -d)
librelane --manual-pdk -p gf180mcuD --design-dir src -j 4 \
    -c "STA_EXTRA_CORNER_TCL_FILE=$PWD/test/timing/spi_paths.tcl" \
    --only OpenROAD.STAPostPNR -i "$run"/*-openroad-stapostpnr/state_in.json \
    --force-run-dir "$out" src/config_merged.json
python3 test/timing/spi_budget.py "$out"/*-openroad-stapostpnr
```
