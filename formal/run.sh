#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
mkdir -p build
for group in guard queue host; do
    case "$group" in
        guard) files=src/guard.v; expose="" ;;
        queue) files=src/fabric.v; expose="proc; memory_map; expose omega_queue/mem* omega_queue/first omega_queue/rd omega_queue/wr;" ;;
        host) files=src/host.v; expose="proc; expose omega_host/count omega_host/crc omega_host/old_cs omega_host/old_sck;" ;;
    esac
    yosys -ql build/$group.log -p "read_verilog -formal -sv $files; $expose read_verilog -formal -sv formal/$group.sv; prep -top ${group}_proof -flatten; async2sync; dffunmap; chformal -lower; write_smt2 -wires build/$group.smt2"
    for opt in base induction cover; do
        case "$opt" in
            base) switch="" ;;
            induction) switch="-i" ;;
            cover) switch="-c" ;;
        esac
        echo "$group $opt"
        yosys-smtbmc --noprogress -s z3 -t 7 $switch --dump-vcd build/$group-$opt.vcd build/$group.smt2
    done
done
