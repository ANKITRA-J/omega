# Reproduce the Omega experiments

Run from the four-engine repository root. Start with [what passed](../reports/competition/README.md) and [open issues](../BUGS.md). No network, board, PDK or physical archive is needed for the digital workload suite once its tools are installed.

## Audit from a checkout

Start at the repository root. The first comparison needs the history containing `554737d`. Each board archive uses its own directory as the path base. These checks use Python 3.11, Git and `shasum`.

```sh
git diff --exit-code 554737d -- src spec reports/final-checks.json
shasum -a 256 -c reports/design.sha256
shasum -a 256 -c reports/competition/evidence.sha256
shasum -a 256 -c reports/blind30/evidence.sha256
(cd reports/board && shasum -a 256 -c evidence.sha256)
(cd reports/board_links && shasum -a 256 -c evidence.sha256)
(cd reports/board_60mhz && shasum -a 256 -c evidence.sha256)
python3 verification/bench/audit_results.py
python3 verification/priority3/results.py
python3 verification/board_audit.py
```

The first Python audit verifies the design and competition manifests, decodes the UART, SPI and I²C capture, checks P7 release at IRQ and recounts the original campaigns. The second reconciles [later mutation results](../reports/competition/priority3/README.md) with equivalence certificates. To rerun the selected mutation pools and proofs, follow that report and use `sh verification/priority3/run.sh`.

The [board audit](../verification/board_audit.py) uses a bitwise CRC implementation and checks the [pi3 logs](../reports/board/README.md) against the expected responses. It separates 1,306 full valid CRC records and 26 full rejections from four transfers in paired status summaries. It reconstructs the 12 concurrent capture packets and verifies all four veto traces. It also rebuilds [the chart](../reports/board/pi3-cliff.svg) in memory from the three sweep logs. To export a copy use `python3 verification/board_plot.py > /tmp/omega-pi3-cliff.svg`. See [the Arty guide](arty.md) for physical connections and the three-case local wrapper simulation.

## Replay the sealed run and test the checkers

Use the simulator tools listed below, Python 3.11 with assertions enabled and KLayout 0.30.14 in the same Python environment. KLayout 0.29.12 has an incompatible cross-reference API for the boundary comparison.

```sh
sh verification/bench/build.sh
python3 verification/blind30/replay_raw.py
python3 verification/blind30/spec_audit.py
python3 verification/meta_check.py
```

The first replay reproduces the original 15/30, including failures. The second scores the same firmware against the public briefs after disclosure, with 30/30 tasks, 123/123 cases and 39/39 broken programs rejected. These are synthetic simulation tasks. The [archive](../reports/blind30/README.md) records the assumptions.

[The checker audit](../verification/meta_check.py) creates two fresh temporary trees per test. In the first, an unmodified checker must accept valid input and detect a known defect. In the second, the audit replaces one function body with a successful return or result. Only the expected outer failure counts as detection. An accepted stub is an escape. A broken baseline or unrelated error fails the audit separately. The hardware CRC probe preserves the rate classification so it tests acceptance of an incorrect CRC. No programmer or live hardware is accessed.

The [eight results](../reports/meta-check.txt) include the original practice, host and Blind-30 tests plus [paired probes](../verification/meta_probes.py) for the archived CRC, a swapped SRAM address pair, a metal short, a failed proof certificate and negative fast hold slack. The KLayout and timing fixtures exercise the actual check functions on small inputs. They do not repeat whole-chip sign-off, certify external tools or establish that arbitrary checker faults will be detected. During development, the SRAM swap was initially counted as an infrastructure error because the boundary helper raises `ValueError`. The recorded run checks that specific diagnostic.

## One-command demo

Use Python 3.11, GNU Make, Icarus Verilog and vvp (tested with 13), Verilator 5.054 or newer and a C++20 compiler. Use normal Python with assertions enabled. The build looks for Verilator on PATH, then in the local Apio OSS CAD Suite on macOS. The [workflow](../.github/workflows/test.yaml) shows the Python package setup. A system Verilator installation needs no Python Verilator package.

```sh
make competition
```

The runner builds a shared library from the ASIC top and behavioral IHP SRAMs in a temporary directory. It prints a new `build/competition/run.*` directory containing the logs, waveform and change-only CSVs. Run one suite at a time per working copy. It shares compiled and intermediate files. The short run includes 1,000 SPI transfers, 20 fault pairs, the full 35-burst sweep, the fabric test, 32 random instruction cases plus directed cases, practice scoring and an Icarus SPI replay. A nonzero exit identifies a failed check.

The suite also runs [CAN, USB and Ethernet tests](links.md). Compare `links.log` and `bus.log` with the [pin-level results](../reports/competition/links.log) and [Arty wrapper simulation](../reports/competition/bus.log). No board or FPGA build tools are needed for these tests.

Open `concurrent.svg` in that run directory. In the lower window look for P7 output enable falling when IRQ rises. The pull-up restores P7. SPI and stretched I²C remain in progress. Read the paired comparison in `concurrency.log`. Drive values alone are insufficient because a released pin can also read high.

## Generate the programs

```sh
mkdir -p build/competition
python3 tools/multibus.py --fault --binary build/competition/veto.bin
python3 tools/multibus.py --binary build/competition/control.bin
python3 tools/stream.py 256 --binary build/competition/stream256.bin
python3 tools/lin_target.py 0x22 1243 --binary build/competition/lin.bin
```

Each binary contains consecutive big-endian 48-bit host frames, beginning with abort. These are loader inputs. They cannot configure an FPGA by themselves. Check [pin rules and host framing](architecture.md) before connecting a target. The four engines in the concurrent example use P4 for UART, P5/P6 for I²C, P0–P3 for SPI and P7 for the test fault. P7 is the external trigger in the **separate** paired UART to SPI audit workload.

The Python scheduler emits ordinary assembly. For example, give P2 a 30-clock open-drain low pulse followed by 90 clocks released.

```sh
PYTHONPATH=tools python3 - <<'PY'
from wire import Schedule, compile_lanes
from omega import assemble, image
s = Schedule({2: 'od'})
s.hold(2, 0, 30)
s.hold(2, 1, 90)
programs, rules = compile_lanes({0: s})
print(programs[0])
print(len(assemble(programs[0])), 'words,', len(image(programs, rules)), 'boot frames')
PY
```

Time zero is the first scheduled write after the guard delay. Each hold schedules one pad change, then advances the engine clock budget. Separate engines can execute in parallel. In open-drain mode a logical one releases the pin. The compiler checks declared pins, unique ownership, positive whole-clock durations and program capacity. It does not prove deadlines for arbitrary assembly, input-dependent branches or queue stalls. [Tool checks](../verification/bench/check_tools.py) exercise refusals. The [pulse learner](../verification/bench/pattern_check.py) uses a host to infer two exact widths at constant period. It rejects ambiguous training data.

## Larger campaigns

Run `make competition` first to build the pin interface. This shell block creates a fresh log folder and stops on error. Each mutation pass writes the same intermediate file, so keep the copies separate.

```sh
(
  set -eu
  out=$(mktemp -d build/competition/campaign.XXXXXXXX)
  echo "$out"
  for i in 0 2500 5000 7500; do
    python3 verification/bench/containment.py --start "$i" --count 2500 >"$out/containment-$i.log" 2>&1
  done
  python3 verification/bench/spi_stress.py --count 100000 >"$out/spi.log" 2>&1
  python3 verification/bench/fabric.py --cycles 100000 >"$out/fabric.log" 2>&1
  python3 verification/bench/stream_check.py >"$out/stream.log" 2>&1
  python3 verification/reference.py --random-cases 10000 >"$out/reference.log" 2>&1
  python3 verification/reference.py --random-cases 10000 --timers >"$out/reference-timers.log" 2>&1
  python3 verification/bench/mutations.py --count 2002 >"$out/mutations.log" 2>&1
  cp build/competition/mutants.csv "$out/mutants-first.csv"
  python3 verification/bench/mutations.py --count 2002 --timers >"$out/mutations-timers.log" 2>&1
  cp build/competition/mutants.csv "$out/mutants-timers.csv"
)
```

To replay a particular trial, use `python3 verification/bench/containment.py --start 42 --count 1 --save-example` with its original index. Seed is 0xa617 plus the index. The five causes rotate deterministically. Payloads, training periods, affected transfer and trigger time vary. Read `build/competition/veto.csv` as change records. Each packed sample has drive in bits 7–0, output enables in 15–8 and dedicated outputs in 23–16.

## Additional checks and propagation delays

The original regression also needs the packages in [test/requirements.txt](../test/requirements.txt). For cocotb parity, place the checkout and virtual environment in paths without spaces. Formal checks require Yosys, yosys-smtbmc and Z3.

```sh
make test parity mutations lint selftest arty-sim
make formal competition-formal
make equivalence  # needs Git revision 7f2d7a6
make sweep        # each of 64 sampled return-bit flips and eight clean bursts
make fpga         # FPGA memory adapter and Xilinx mapping
make status
python3 tools/test_run.py --filter live_fault
python3 tools/demo.py audit
shasum -a 256 -c reports/design.sha256
shasum -a 256 -c reports/competition/evidence.sha256
```

The [self-test](../reports/selftest.txt) sends `00 FF 55 AA 81 01 FD 73`. The source and clean readback CRCs are both `D1F173D7`. Inverting return bit 19 changes only the readback CRC to `67B0B9E0`. The live-fault simulation uses separate firmware for a UART-to-SPI bridge and a deliberate open-drain violation. The demo command prints 48-bit loader frames.

The following commands additionally require the original local `build/physical/final` archive, Git history including `554737d` and the PDK standard-cell simulation models. Set PDK_ROOT to the directory containing `ihp-sg13cmos5l`. The original machine has a simulation model tree in `../.local/sim-models`.

```sh
export PDK_ROOT="$PWD/../.local/sim-models"
python3 verification/bench/freeze.py
make competition-timed
python3 verification/bench/replay.py --timed --output build/competition/full-new
```

The freeze check verifies the protected paths and GDS. The make target runs the eight-frame pilot. The final replay needs a fresh output directory and runs 257 frames. Each run starts with RTL and verifies the netlist and SDF hashes before simulation. Pass `--corners nom_fast_1p32V_m40C` to repeat one corner. The testbench checks idle release, MISO timing samples, bit values, byte order and IRQ. Icarus uses cell propagation and instrumented wire and SRAM delays. Setup and hold come from extracted static timing. Preserve the archived inputs if a later tool produces different results.

## Blind protocol procedure

1. Have an independent evaluator define 30 unfamiliar exchanges. Agree on allowed directions, maximum duration, tolerances, scoring, time limits and permitted tools in advance. Include malformed frames and boundary values. Select tasks before seeing scores.
2. The evaluator keeps private stimulus and expected edges, publishes the public brief, a unique ID and the vector file SHA-256, and independently checks the expected results. Every file must be hashed as exact bytes. The implementer sees only the brief and public examples.
3. Build firmware against the frozen design. Submit its digest and elapsed effort before revealing any hidden cases. Retain the original files. The evaluator controls the runner and its build.
4. Score once per first attempt, retain failures and publish reruns separately. A commitment establishes file identity only. Independent authorship and withheld inputs require a real separation of roles.

[Example reply](../verification/practice/reply.json) and [vectors](../verification/practice/vectors.json) are public practice. The current judge handles bounded pin exchanges ending in halt. Each input is `[duration, external_pad_levels]`, with at most 2,000,000 clocks per case. Each expected transition is `[earliest, latest, output_enable, driven_value]` with inclusive bounds from the first post-boot sample at zero. It rejects extra, missing or mistimed transitions, unexpected dedicated outputs UO1–7, unreleased pads and wrong final status. Use a different independent oracle for adaptive interactive peers beyond this format.

```sh
python3 verification/bench/challenge.py --practice
# Evaluator only, after both commitments
python3 verification/bench/challenge.py --firmware reply.json --vectors vectors.json \
  --firmware-sha256 "$FIRMWARE_SHA256" --vectors-sha256 "$VECTORS_SHA256" \
  --output attempt-01.json
```

A scored run creates its output exclusively and refuses an existing path. Store the evidence with the evaluator so a fresh filename cannot disguise a retry. The [Blind-30 archive](../reports/blind30/README.md) preserves the original 15/30 sealed score and a 30/30 post-disclosure audit against public contracts. Run `python3 verification/blind30/replay_raw.py` and `python3 verification/blind30/spec_audit.py` after building the simulator. Both compare against saved results without rewriting them.
