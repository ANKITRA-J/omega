#!/bin/zsh
# Uses an existing environment and installs nothing.
set -eu
cd "$(dirname "$0")"
export PATH="/opt/homebrew/bin:$PATH"
if [[ -f .venv/bin/activate ]]; then
    source .venv/bin/activate
elif [[ -f ../.venv/bin/activate ]]; then
    source ../.venv/bin/activate
fi
if [[ -z "${PDK_ROOT:-}" && -d ../.local/sim-models/ihp-sg13cmos5l ]]; then
    export PDK_ROOT="$PWD/../.local/sim-models"
fi
make test formal mutations selftest
if [[ -n "${PDK_ROOT:-}" && -f build/synth/omega.v ]]; then
    make gates
else
    echo "Gate replay needs PDK_ROOT and build/synth/omega.v. Skipping it."
fi
