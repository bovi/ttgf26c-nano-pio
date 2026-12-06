OPEN_PIO ?= build/open-pio
BUILD := build
.PHONY: all
all: $(BUILD)/target.bin $(BUILD)/peer.bin

$(BUILD):
	mkdir -p $@

$(BUILD)/target.json: target.v bench_uart.v ../src/project.v | $(BUILD)
	yosys -ql $(BUILD)/target-synth.log -p 'read_verilog $^; synth_ice40 -top target -json $@'

$(BUILD)/target.asc: $(BUILD)/target.json target.pcf
	nextpnr-ice40 --hx1k --package tq144 --freq 12 --pcf target.pcf --json $< --asc $@ --log $(BUILD)/target-pnr.log

$(BUILD)/target.bin: $(BUILD)/target.asc
	icepack $< $@

$(BUILD)/peer.bin: $(addprefix $(OPEN_PIO)/,fpga/protocol-peer/board.v fpga/protocol-peer/bench_sequencer.v src/open_pio_management.v fpga/harness/board.pcf fpga/protocol-peer/Makefile)
	$(MAKE) -C $(OPEN_PIO)/fpga/protocol-peer BUILD_DIR=$(abspath $(BUILD)/instrument) bitstream
	cp $(BUILD)/instrument/peer.bin $@
