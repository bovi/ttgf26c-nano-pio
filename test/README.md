# Verification

Run `make -C test` for RTL simulation and `(cd test/formal && yosys -s pads.ys)` for the pad and host-interface proof. The simulation covers SPI timing and bit order, trigger pulses, instruction decoding, pin ownership, handshakes, faults and reset recovery.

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
