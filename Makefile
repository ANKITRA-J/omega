PYTHON ?= python3
CXX ?= c++
NETLIST ?= build/synth/omega.v
GLOBAL_NETLIST ?= build/physical/global.nl.v
.PHONY: test unit sim formal gates lint parity peer mutations waves
test: unit reference peer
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
	@for f in ports audit bridge adaptive burst; do cmp build/icarus/$$f.csv build/verilator/$$f.csv || exit 1; done
formal:
	./formal/run.sh
equivalence:
	$(PYTHON) formal/equivalence.py
gates: sim
	$(PYTHON) tools/test_run.py --gates "$(NETLIST)"
	@for f in ports audit bridge adaptive burst; do cmp build/icarus/$$f.csv build/gate/$$f.csv || exit 1; done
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
	@for f in ports audit bridge adaptive burst; do cmp build/icarus/$$f.csv build/fpga/$$f.csv || exit 1; done
	yosys -ql build/xc7.log fpga/xc7.ys

.PHONY: selftest equivalence
selftest:
	$(PYTHON) tools/selftest.py
	iverilog -g2012 -Isrc -Ibuild -DSIM -s selftest_tb -o build/selftest.vvp src/*.v fpga/sram.v fpga/selftest.v fpga/ulx3s.v fpga/selftest_tb.v
	vvp build/selftest.vvp

.PHONY: ulx3s
ulx3s: selftest
	yosys -ql build/ulx3s.log fpga/ulx3s.ys
	yowasp-nextpnr-ecp5 --85k --package CABGA381 --speed 6 --seed 1 --freq 25 \
	  --json build/ulx3s.json --lpf fpga/ulx3s.lpf --textcfg build/ulx3s.config \
	  --report build/ulx3s-timing.json > build/ulx3s-route.log 2>&1
	yowasp-ecppack --compress build/ulx3s.config build/omega-ulx3s.bit


.PHONY: global-gates
global-gates: sim
	$(PYTHON) tools/test_run.py --global-gates "$(GLOBAL_NETLIST)"
	@for f in ports audit bridge adaptive burst; do cmp build/icarus/$$f.csv build/global-gate/$$f.csv || exit 1; done

.PHONY: sweep
sweep:
	OMEGA_SWEEP=1 $(PYTHON) tools/test_run.py --sim verilator --filter burst

.PHONY: arty-sim arty arty-link arty-bus
arty-bus:
	sh verification/bench/build.sh
	$(PYTHON) verification/bench/links.py
	$(PYTHON) verification/bench/bus.py
	$(PYTHON) tools/arty_build.py arty_bus

arty-sim:
	$(PYTHON) tools/arty_link.py
	$(PYTHON) tools/selftest.py
	iverilog -g2012 -Isrc -Ibuild -DSIM -s arty_tb -o build/arty-link.vvp src/*.v fpga/sram.v fpga/arty_clock.v fpga/arty_link.v fpga/arty_tb.v
	vvp build/arty-link.vvp
	iverilog -g2012 -Isrc -Ibuild -DSIM -s arty_buttons_tb -o build/arty-buttons.vvp src/*.v fpga/sram.v fpga/arty_clock.v fpga/arty.v fpga/arty_tb.v fpga/ulx3s.v fpga/selftest.v
	vvp build/arty-buttons.vvp
arty: arty-sim
	$(PYTHON) tools/arty_build.py arty
arty-link: arty-sim
	$(PYTHON) tools/arty_build.py arty_link

.PHONY: reference
reference:
	$(PYTHON) verification/reference.py

.PHONY: status
status:
	$(PYTHON) tools/route_status.py

.PHONY: competition competition-formal competition-timed
competition:
	PYTHON="$(PYTHON)" sh verification/bench/run.sh
competition-formal:
	sh formal/extra.sh
competition-timed:
	$(PYTHON) verification/bench/freeze.py
	$(PYTHON) verification/bench/replay.py --timed --pilot
