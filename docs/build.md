# Reproduce the experiments

Use Python 3.11, Icarus Verilog 13, a C++17 compiler and make for the default suite. From a clean checkout use a Python environment and install the dependencies in test/requirements.txt. Run `make test`. This includes `make reference`, which compares architectural state and issued transactions against a standalone Python instruction interpreter. The harness uses fixed input levels, synchronous instruction RAM and always-ready queues. The root runner handles paths containing spaces. The separate `test/Makefile` is the Tiny Tapeout CI entry point and needs a checkout path without spaces.

Use `make formal` with recent Yosys, yosys-smtbmc and Z3. The loader base and induction passes accept arbitrary decoded packets. The cover run uses formal/loader-cover.smtc only to accelerate the two witnesses. Separate traces are written under build. For `make equivalence`, use a clone that includes Git commit 7f2d7a6. The equivalence script exposes the state of the engine, queue and guard and compares all next-state vectors and outputs under arbitrary shared two-state inputs. For `make parity` use Verilator 5.054 and a C++20 compiler. `make mutations` uses isolated copies, requires assertion failures in the targeted tests and leaves the working RTL unchanged. `make waves` requests an FST. Each run in build/icarus, build/verilator or build/gate replaces that simulator's local results.

## Physical probe

Start in a clean checkout in a directory without spaces. The commands below are for the native Apple Silicon tool environment. Use a separate environment for physical work. Put the PDK, temporary directory and the checkout on volumes with free space. The PDK/tool versions correspond to the [Tiny Tapeout IHP action](https://github.com/TinyTapeout/tt-gds-action/tree/ttihp27a). This project uses the [SRAM example](https://github.com/TinyTapeout/ttihp-cmos5l-sram-example) power-stripe plugin.

```sh
git clone https://github.com/TinyTapeout/tt-support-tools.git tt
git -C tt checkout 18d837117bb87eb958fb0bd8702b498aed1652f7
python3.11 -m venv .flow
source .flow/bin/activate
export PDK=ihp-sg13cmos5l
export PDK_ROOT="$HOME/omega-pdk"
export DYLD_FALLBACK_LIBRARY_PATH="/opt/homebrew/lib:/usr/local/lib:/usr/lib"
grep -v '^klayout==' tt/requirements.txt > .flow/native.txt
python -m pip install -r .flow/native.txt -r test/requirements.txt \
  'librelane[tools]==3.1.0' 'klayout==0.30.14' 'verilator==5.54.0' \
  'lln-openroad==26.4.post6'
export VERILATOR_ROOT="$(python -c 'import pathlib,verilator; print(pathlib.Path(verilator.__file__).parent)')"
export PATH="$VERILATOR_ROOT/bin:$PATH"
ciel enable --pdk-root "$PDK_ROOT" --pdk-family ihp-sg13 e73adb4045731ddec21634146d536380057f6a26
python tools/physical.py runs/omega
```

On this Mac LibreLane's reporting code could not write its SDC dump to /dev/stdout. In the dedicated environment only, `python tools/macos_sdc.py` applies a reporting-only fix for 3.1.0. It saves a backup and leaves timing constraints unchanged. Run the physical probe with a new output directory on retries.

The normal Classic flow runs Project.OptimizeOmega immediately after its first global antenna repair. This is a LibreLane 3.1.0 composite step in librelane_plugin_closure.py. It invokes timing repair, electrical repair, antenna repair, the joint timing pass, a new antenna pass and an incremental load repair followed by a fresh antenna check. The last step keeps existing guides on other nets. The 16.666 ns clock, derates and Metal4 limit stay in force.

The diagnostic script splits this sequence into separate processes to record the intermediate timing numbers. Its temporary configs are separate from the normal merged file. The first command above stops after the global checks. To include detailed routing and post-route extraction, use a new directory and the option below instead. For the complete flow use the finish option and put the standalone KLayout executable on PATH alongside Magic and Netgen. The local standalone KLayout was 0.30.14.

```sh
python tools/physical.py runs/timing --through timing
python tools/physical.py runs/full --through finish
```

Add `--snapshots` for an ODB after each detailed routing iteration. These partial databases are for diagnosis only. Only one of those runs is necessary for a given experiment. For a standard Tiny Tapeout build, follow the [local hardening procedure](https://tinytapeout.com/guides/local-hardening/) in a checkout without spaces. The plugin depends on the LibreLane 3.1.0 composite step interface. Check plugin discovery after any tool version change.

## Gate-level replay

```sh
make gates NETLIST="$(echo runs/omega/base/*-yosys-synthesis/tt_um_ankitraj_interval.nl.v)"
make global-gates GLOBAL_NETLIST="$(echo runs/omega/inc/01-*/tt_um_ankitraj_interval.nl.v)"
python tools/evidence.py --runs runs/omega --global-gate
```

The evidence command expects `make parity fpga` and both gate replays to have finished. It reads the XML from each run and refuses mismatched trace hashes or skipped tests. The local checkout caches the unpowered netlists under build/synth and build/physical. The tests use the matching functional standard-cell and IHP SRAM models. Routed delay testing needs SDF and timing-aware models.

## SRAM power diagnostics

The first PDN check runs before the stripe extension. Inspect the final ODB separately using `read_db` and OpenROAD's `check_power_grid -net VGND` and `check_power_grid -net VPWR`. Run these checks separately because a failure stops the interpreter. Save the VPWR messages to a file, then run the checks below.

```sh
python tools/metal_check.py reports/power-warnings.log
python tools/check_sram.py runs/omega/inc/01-*/tt_um_ankitraj_interval.def
```

The first diagnostic intersects the reported boxes with source Metal4 drawings. The second reads the vertical VPWR and VGND stripes in the DEF, the placed orientations and the LEF ports. It extracts the connected shapes from the two source GDS macros using drawing layers 8, 19, 10, 29, 30, 49 and 50, in order. It checks every port center, requires separate VDD, VDDARRAY and VSS nets inside each SRAM and verifies actual stripe contacts against the intended conductors. It cannot check standard-cell connections, full-chip routing, transistors or voltage drop.

## FPGA

Run `make fpga` for pin replay with synchronous full-word RAMs and a separate XC7 synthesis. The adapter implements the connections used by the core. It omits byte masking, BIST and physical macro delays. Run `make selftest` to exercise the standalone fixture or follow [the ULX3S build](fpga.md) for a board bitstream. Run `python tools/evidence.py --board` after a successful board build to refresh the resource and timing summary.

The [Arty guide](arty.md) describes the additional board targets. `make arty-sim` uses only Icarus and Python. It checks the 100 MHz input model, buttons, external SPI loader, UART input and bidirectional SPI pad samples. The router records its clock-tree warning in each result file.
