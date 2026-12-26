#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
mkdir -p build
for group in guard queue host temporal isolation loader; do
    depth=7
    bench=formal/$group.sv
    case "$group" in
        loader) depth=10 ;;
        guard) files=src/guard.v; expose="" ;;
        queue) files=src/fabric.v; expose="proc; memory_map; expose omega_queue/mem* omega_queue/first omega_queue/rd omega_queue/wr;" ;;
        temporal|isolation) files=src/guard.v; bench=formal/temporal.sv; expose="proc; expose omega_guard/low_ticks* omega_guard/stable*;" ;;
        host) files=src/host.v; expose="proc; expose omega_host/count omega_host/crc omega_host/old_cs omega_host/old_sck;" ;;
    esac
    if [ "$group" = loader ]; then
        yosys -ql build/loader.log -s formal/loader.ys
    else
        yosys -ql build/$group.log -p "read_verilog -formal -sv $files; $expose read_verilog -formal -sv $bench; prep -top ${group}_proof -flatten; async2sync; dffunmap; chformal -lower; write_smt2 -wires build/$group.smt2"
    fi
    for opt in base induction cover; do
        case "$opt" in
            base) switch="" ;;
            induction) switch="-i" ;;
            cover) switch="-c" ;;
        esac
        # Direct only the loader witnesses. Keep both proof phases unrestricted.
        if [ "$group-$opt" = loader-cover ]; then
            switch="-c --smtc formal/loader-cover.smtc"
        fi
        echo "$group $opt"
        yosys-smtbmc --noprogress -s z3 -t "$depth" $switch --dump-vcd build/$group-$opt-%.vcd build/$group.smt2
    done
done
