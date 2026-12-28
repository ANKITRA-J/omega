#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
dir=$(mktemp -d /tmp/omega-timeout.XXXXXXXX)
trap 'rm -rf "$dir"' EXIT
yosys -ql "$dir/model.log" -p "read_verilog -Isrc -sv -formal src/engine.v; proc;
expose omega_engine/prime omega_engine/last_word omega_engine/delay_left omega_engine/waited omega_engine/ir omega_engine/age omega_engine/divider omega_engine/since_edge;
read_verilog -sv -formal verification/priority3/timeout.sv;
prep -top timeout_proof -flatten; async2sync; dffunmap; chformal -lower;
write_smt2 -wires $dir/model.smt2"
for mode in base induction cover; do
    case "$mode" in
        base) opt="" ;;
        induction) opt="-i" ;;
        cover) opt="-c" ;;
    esac
    echo "timeout $mode"
    yosys-smtbmc --noprogress -s z3 -t 12 $opt "$dir/model.smt2"
done
