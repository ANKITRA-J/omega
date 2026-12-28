#!/bin/sh
# One command, separate logs. Existing published evidence is never overwritten.
set -eu
cd "$(dirname "$0")/../.."
dir=build/competition
mkdir -p "$dir"
log=$(mktemp -d "$dir/run.XXXXXXXX")
echo "Run logs in $log"
python=${PYTHON:-python3}
bench=verification/bench
run() {
  name=$1
  shift
  echo "Running $name"
  if "$@" >"$log/$name.log" 2>&1; then
    tail -n 1 "$log/$name.log"
  else
    cat "$log/$name.log" >&2
    exit 1
  fi
}
run build sh "$bench/build.sh"
run assembly "$python" test/test_assembler.py -v
for suite in peers scan rom concurrency pattern_check frames symbols edges ethernet links bus lin check_tools host_check; do
  run "$suite" "$python" "$bench/$suite.py"
done
cp "$dir"/concurrent.csv "$dir"/concurrent.svg "$log/"
run challenge "$python" "$bench/challenge.py" --practice
run fabric "$python" "$bench/fabric.py"
run spi "$python" "$bench/spi_stress.py" --count 1000
run stream "$python" "$bench/stream_check.py"
run containment "$python" "$bench/containment.py" --count 20 --save-example
cp "$dir"/veto.csv "$log/"
run reference "$python" verification/reference.py --random-cases 32 --timers
run replay-rtl "$python" "$bench/replay.py"
echo "PASS $log"
