#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
dir=build/bounds
mkdir -p "$dir"
yosys -V
z3 --version
for group in edge isolation; do
    yosys -ql "$dir/$group.log" -p "read_verilog -formal -sv src/guard.v; proc; expose omega_guard/low_ticks* omega_guard/stable*; read_verilog -formal -sv formal/temporal.sv formal/bounds/edge.sv; prep -top ${group}_proof -flatten; async2sync; dffunmap; chformal -lower; write_smt2 -wires $dir/$group.smt2"
    for mode in base induction cover; do
        case $mode in
            base) switch="" ;;
            induction) switch="-i" ;;
            cover) switch="-c --dump-vcd $dir/$group-%.vcd" ;;
        esac
        yosys-smtbmc --noprogress -s z3 -t 7 $switch "$dir/$group.smt2" > "$dir/$group-$mode.log" || { cat "$dir/$group-$mode.log"; exit 1; }
        grep -q 'Status: PASSED' "$dir/$group-$mode.log"
        if [ "$mode" = cover ]; then
            count=$(grep -c 'Reached cover statement' "$dir/$group-$mode.log")
            case "$group:$count" in edge:6|isolation:1) ;; *) exit 1 ;; esac
            echo "$group witnesses $count"
        fi
        echo "$group $mode PASS"
    done
done
yosys -ql "$dir/fabric.log" -p "read_verilog -formal -sv src/fabric.v; prep -top omega_fabric -flatten; memory_map; opt; dffunmap; write_smt2 -wires $dir/fabric.smt2"
python3 formal/bounds/fabric.py
