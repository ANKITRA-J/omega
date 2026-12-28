#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
dir=build/competition/proofs
mkdir -p "$dir"
for group in policy codec_step; do
    case "$group" in
        policy) module=guard ;;
        codec_step) module=codec ;;
    esac
    yosys -ql "$dir/$group.log" -p "read_verilog -formal -sv src/$module.v formal/$group.sv; prep -top ${group}_proof -flatten; async2sync; dffunmap; chformal -lower; write_smt2 -wires $dir/$group.smt2"
    for mode in base induction cover; do
        case "$mode" in
            base) opt="" ;;
            induction) opt="-i" ;;
            cover) opt="-c" ;;
        esac
        echo "$group $mode"
        yosys-smtbmc --noprogress -s z3 -t 6 $opt --dump-vcd "$dir/$group-$mode-%.vcd" "$dir/$group.smt2"
    done
done
