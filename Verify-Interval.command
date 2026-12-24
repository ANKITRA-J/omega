#!/bin/zsh
# Local Mac launcher. Uses an existing environment and installs nothing.
set -e
cd "$(dirname "$0")"
export PATH="/opt/homebrew/bin:$PATH"
if [[ -f .venv/bin/activate ]]; then
    source .venv/bin/activate
elif [[ -f ../.venv/bin/activate && -d ../.local/sim-models ]]; then
    source ../.venv/bin/activate
fi
export PDK="${PDK:-ihp-sg13cmos5l}"
if [[ -z "$PDK_ROOT" && -d ../.local/sim-models ]]; then
    export PDK_ROOT="$PWD/../.local/sim-models"
fi
python3 test/test_assembler.py -v
python3 tools/regression.py
python3 tools/regression.py --mutate
make formal
echo "RTL and formal checks complete. All three intentional faults were detected."
if [[ -n "$PDK_ROOT" && -f tt_submission/tt_um_ankitraj_interval.v ]]; then
    python3 tools/regression.py --gates tt_submission/tt_um_ankitraj_interval.v
    for stream in uart spi i2c; do
        cmp "build/rtl/output/$stream.csv" "build/gl/output/$stream.csv"
    done
    echo "Gate simulation passed and all three exported traces match RTL."
else
    echo "Gate simulation skipped. Supply PDK_ROOT and the local tt_submission netlist."
fi
