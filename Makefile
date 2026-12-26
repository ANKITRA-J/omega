PYTHON ?= python3
CXX ?= c++
NETLIST ?= build/synth/omega.v
.PHONY: test unit sim formal gates lint parity peer mutations waves
test: unit peer
unit:
	$(PYTHON) tools/omega.py --check
	$(PYTHON) test/test_assembler.py -v
sim:
	$(PYTHON) tools/test_run.py
peer: sim
	$(CXX) -std=c++17 -O2 -Wall -Wextra verification/peer.cpp -o build/peer
	build/peer build/icarus/audit.csv
parity: sim
	$(PYTHON) tools/test_run.py --sim verilator
	@for f in ports audit bridge adaptive; do cmp build/icarus/$$f.csv build/verilator/$$f.csv || exit 1; done
formal:
	./formal/run.sh
gates: sim
	$(PYTHON) tools/test_run.py --gates "$(NETLIST)"
	@for f in ports audit bridge adaptive; do cmp build/icarus/$$f.csv build/gate/$$f.csv || exit 1; done
lint:
	iverilog -Wall -g2012 -Isrc -tnull src/*.v
	verilator --lint-only -Isrc --top-module tt_um_ankitraj_interval src/*.v
mutations:
	$(PYTHON) tools/mutate.py
waves:
	$(PYTHON) tools/test_run.py --waves

.PHONY: fpga
fpga: sim
	$(PYTHON) tools/test_run.py --fpga
	@for f in ports audit bridge adaptive; do cmp build/icarus/$$f.csv build/fpga/$$f.csv || exit 1; done
	yosys -ql build/xc7.log fpga/xc7.ys
