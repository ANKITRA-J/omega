#!/bin/sh
# Add a UI sampler only to a disposable copy of the existing pin driver.
set -eu
cd "$(dirname "$0")/../.."
out=build/concurrency
mkdir -p "$out"
work=$(mktemp -d /tmp/omega-readback.XXXXXXXX)
trap 'rm -rf "$work"' EXIT
bench="$work/verification/bench"
mkdir -p "$bench"
ln -s "$PWD/src" "$work/src"
ln -s "$PWD/test" "$work/test"
cp verification/bench/build.sh "$bench"
cat verification/bench/chip.cpp reports/concurrency/observe.cpp > "$bench/chip.cpp"
sh "$bench/build.sh"
cp "$work/build/competition/omega.so" "$out/omega.so"
