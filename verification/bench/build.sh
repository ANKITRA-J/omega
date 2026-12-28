#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
mkdir -p build/competition
# The Apple Silicon bench also ships Verilator in the local Apio toolchain.
if ! command -v verilator >/dev/null 2>&1; then
  apio_bin="${HOME:-}/.apio/packages/oss-cad-suite/bin"
  if [ ! -x "$apio_bin/verilator" ]; then
    echo "Put Verilator 5.054 or later on PATH (see docs/competition.md)" >&2
    exit 1
  fi
  unset VERILATOR_ROOT
  PATH="$apio_bin:$PATH"
  export PATH
fi
# Keep absolute paths containing spaces out of generated make recipes.
work=$(mktemp -d /tmp/omega-pins.XXXXXXXX)
trap 'rm -rf "$work"' EXIT
mkdir "$work/src"
cp src/*.v src/isa.vh test/sram_model/*.v "$work/src"
cp verification/bench/chip.cpp "$work"
(
  cd "$work"
  verilator --version
  verilator --cc --prefix Vomega --top-module tt_um_ankitraj_interval \
    -Isrc -DSIM -DFUNCTIONAL -Wno-fatal --no-timing --assert \
    -CFLAGS '-fPIC -std=c++20' -LDFLAGS '-shared' --exe chip.cpp \
    --build -j 3 -o omega.so src/*.v
)
cp "$work/obj_dir/omega.so" build/competition/
