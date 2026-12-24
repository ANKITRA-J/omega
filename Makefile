PYTHON ?= python3

.PHONY: test unit sim mutations formal gates lint examples waves
test: unit sim
unit:
	$(PYTHON) test/test_assembler.py -v
sim:
	$(PYTHON) tools/regression.py
mutations:
	$(PYTHON) tools/regression.py --mutate
formal:
	./formal/run.sh
gates:
	$(PYTHON) tools/regression.py --gates tt_submission/tt_um_ankitraj_interval.v
lint:
	iverilog -Wall -g2012 -tnull src/*.v
	verilator --lint-only --top-module tt_um_ankitraj_interval src/*.v
examples:
	$(PYTHON) tools/examples.py
waves:
	$(PYTHON) tools/waves.py
