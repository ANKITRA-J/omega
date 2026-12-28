#!/bin/sh
# Run from any directory. Always allocate a fresh log tree.
set -eu
cd "$(dirname "$0")/../.."
mkdir -p build/priority3
dir=$(mktemp -d build/priority3/run.XXXXXXXX)
echo "Priority 3 logs in $dir"
python=${PYTHON:-python3}
bench=verification/priority3
export PYTHONDONTWRITEBYTECODE=1
run() {
    log=$1
    shift
    echo "Running $log"
    if "$@" >"$dir/$log.log" 2>&1; then
        tail -1 "$dir/$log.log"
    else
        cat "$dir/$log.log" >&2
        exit 1
    fi
}
{
    "$python" --version
    iverilog -V 2>/dev/null | head -1
    yosys -V
    z3 --version
} >"$dir/versions.log"
run recheck "$python" -u "$bench/recheck.py" "$dir/data"
run engine "$python" -u "$bench/campaign.py" "$dir/data" engine
run modules "$python" -u "$bench/campaign.py" "$dir/data" guard fabric codec host
run equivalence "$python" -u "$bench/equivalence.py" "$dir/data"
run module-proofs "$python" -u "$bench/module_proofs.py" "$dir/data"
run timeout sh "$bench/timeout.sh"
run summary "$python" "$bench/results.py" "$dir/data"
cat "$dir/summary.log"
