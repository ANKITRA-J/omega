#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
mkdir -p build
yosys -ql build/formal.log -p 'read_verilog -formal -sv src/engine.v formal/safety.sv; prep -top safety; async2sync; dffunmap; chformal -lower; write_smt2 -wires build/safety.smt2'
yosys-smtbmc --noprogress -s z3 -t 5 --dump-vcd build/failure.vcd build/safety.smt2
yosys-smtbmc --noprogress -s z3 -t 5 -i --dump-vcd build/induction.vcd build/safety.smt2

yosys -ql build/loader.log -p 'read_verilog -formal src/store.v; proc; expose interval_store/phase interval_store/staging; read_verilog -formal -sv formal/loader.sv; prep -top loader; async2sync; dffunmap; chformal -lower; write_smt2 -wires build/loader.smt2'
yosys-smtbmc --noprogress -s z3 -t 10 --dump-vcd build/loader-failure.vcd build/loader.smt2
yosys-smtbmc --noprogress -s z3 -t 10 -i --dump-vcd build/loader-induction.vcd build/loader.smt2
