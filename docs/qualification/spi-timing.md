# SPI return timing

For the eight-instruction mode-0 program with BEGIN `8B`, the first MISO bit has a shorter deadline than the seven that follow. At a 10 MHz core clock (2 MHz SCLK), the worst budgets from the nine routed corners are as follows. Values in the table are rounded down to 0.01 ns.

| MISO data | Launch at tile output | Time available from output transition to valid tile input |
| --- | --- | ---: |
| Bit 7 | CS falling | 91.99 ns |
| Bits 6 through 0 | Previous SCLK falling | 191.95 ns |

For a peripheral, subtract the outgoing Tiny Tapeout mux, pad and board delay, then the incoming board, pad and mux delay. The remaining time must cover the peripheral's maximum CS-to-data-valid or clock-to-data-valid time, respectively, plus engineering margin. Keep each bit valid through the normal SPI sampling edge. If the first bit is already valid before CS falls, its launch delay is already satisfied. Packaged-chip and board timing still need measurement.

## Where the cycles go

Number the active core edges from the edge that sets CS low. The SHIFT at edge 3 consumes the synchronized MISO value sampled into the first input flop at edge 1. The next SHIFT at edge 8 consumes the value sampled at edge 6.

| Core edge | SPI program action | External input sampled by the first flop |
| --- | --- | --- |
| 0 | Drive CS low | |
| 1 | Set MOSI bit 7 | MISO bit 7 |
| 2 | Raise SCLK | |
| 3 | SHIFT bit 7 | |
| 4 | Lower SCLK | |
| 5 | LOOP to the next bit | |
| 6 | Set MOSI bit 6 | MISO bit 6 |
| 7 | Raise SCLK | |
| 8 | SHIFT bit 6 | |

The peer therefore has one core period after CS and two after falling SCLK, less path delays. Data that first becomes valid shortly before rising SCLK can already be too late for this program.

## Routed calculation

OpenSTA used the qualified netlist, extracted interconnect, propagated clock tree and GF180 cell libraries. The signoff constraints include 0.25 ns clock uncertainty. At each corner, the analysis combines the maximum falling clock-to-output delay with the tighter of the rising and falling MISO setup paths to the first synchronizer flop. The clock period and corners come from the run configuration. [Per-corner values in nanoseconds](spi-budget.csv)

Adding the constrained external input delay to the reported setup slack gives the latest MISO arrival relative to the start of a one-period check. In the limiting corner, max RC with slow silicon at 125 °C and 3.0 V, this is 99.062469 ns. Subtracting the 7.065950 ns CS output delay leaves 91.996519 ns. For later bits, adding one more 100 ns period and subtracting the 7.110416 ns SCLK output delay leaves 191.952053 ns.

## Verification

The functional RTL and routed-gate regressions drive MISO after observing the actual bus edge. Both alternating patterns (`AA` and `55`) returned correctly with 90 ns first-bit and 190 ns later-bit delays. A 115 ns first bit or 215 ns later bits produced the predicted stale bits. These digital controls check which clock edge consumes the input. The nine-corner static timing analysis supplies the physical delay numbers.

The two-iCEstick bench repeated the experiment at a 1 MHz tile clock. The independent peer measured all four wires at 12 MHz. In each row it verified that the programmed byte was present on MISO at the eight rising SCLK edges. The target reply changed when data missed the earlier input capture edge. [Raw pin captures](icestick.json)

| Measured CS-to-first / falling-SCLK-to-later delay (peer ticks) | Returned for wire byte AA | Returned for wire byte 55 |
| --- | --- | --- |
| 7 / 17 | AA | 55 |
| 21 / 17 | 2A | D5 |
| 7 / 31 | D5 | 2A |

At this bench clock the first and later ideal capture edges are 12 and 24 peer ticks after launch. One peer tick is about 83 ns. The bench establishes the edge relationship, while the 10 MHz ASIC budget comes from the routed macro analysis.

## Reproduce the path reports

Inside the project's GF180 LibreLane environment, start from a completed GDS run in the checkout. Give the run directory as `run` and use an empty directory as `out`. The following reruns only post-route STA.

```bash
run="$PWD/runs/wokwi"
out=$(mktemp -d)
librelane --manual-pdk -p gf180mcuD --design-dir src -j 4 \
    -c "STA_EXTRA_CORNER_TCL_FILE=$PWD/test/timing/spi_paths.tcl" \
    --only OpenROAD.STAPostPNR -i "$run"/*-openroad-stapostpnr/state_in.json \
    --force-run-dir "$out" src/config_merged.json
python3 test/timing/spi_budget.py "$out"/*-openroad-stapostpnr
```
