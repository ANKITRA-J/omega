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

## Routed metal and delay checks

Use the **same post-route checkpoint** for the DEF, streamed GDS, unpowered netlist and all three SDF files. In particular, the intermediate global timing directories inherit pre-placement SDFs. Those files have no routed clock tree and cannot be paired with the repaired netlist. After extraction and KLayout stream-out, run the checks below. Set the variables to the corresponding LibreLane final directories.

```sh
design=tt_um_ankitraj_interval
python tools/check_metal.py "$stream/gds/$design.gds" "$stream/def/$design.def"
for corner in nom_slow_1p08V_125C nom_typ_1p20V_25C nom_fast_1p32V_m40C
do
  python tools/timed.py "$routed/nl/$design.nl.v" \
    "$routed/sdf/$corner/${design}__${corner}.sdf" || exit 1
done
```

The metal check takes one interior sample per LEF access port and each top-level pin rectangle. It transforms the points according to the placed DEF, then probes a KLayout connectivity graph built solely from GDS drawing geometry on Metal1 through Metal4 and their three via layers. Every named net must reach one distinct top-level cluster. Use `--power-only` to check just VPWR and VGND. That mode cannot detect a supply short to an unprobed signal. The full check does not extract transistors, contacts below Metal1, floating debris or design-rule spacing. It supplements DRC and LVS.

The delay test runs a clean burst and an injected return error at a 16.666 ns period. It uses Icarus 13 with specify paths and the typical entry of each delay triplet **within the selected corner**. Standard-cell propagation arcs use `$sdf_annotate`. The script translates each INTERCONNECT sink and bit-indexed SRAM clock-to-data path to a rising and falling Verilog delay. It rejects unused entries and checks the decoded SPI data and both CRCs. This method is specific to this flat OpenROAD netlist and its OpenSTA SDF format. Icarus does not implement the library timing checks. Use extracted static timing analysis for setup and hold. These two bursts do not establish worst-case timing or replace the pin regression.

After running the physical flow, collect the three corners with `python tools/extracted.py routed=runs/full/candidate`. It checks that the SPEF and SDF originate in the RCX and post-route STA steps of that run. Use multiple name=directory arguments to keep several checkpoints in the table. This command writes reports/extracted.csv by default. Pass `--output` for a separate file.

Run `python tools/direct_lvs.py "$stream/gds/$design.gds" "$stream/odb/$design.odb" runs/device-check` to generate a powered CDL with the standard cells and full SRAM transistor descriptions and run the PDK KLayout deck in deep mode. Use a new directory each time. Source CDL bus brackets are normalized and byte-identical duplicate subcircuits are included once. The resistor models and strict port comparison are left in place. Inspect the comparison report even when the PDK's launcher exits successfully.

## Wire load experiment

The first route had substantially higher capacitance than the global estimate. Capture the latter with OpenROAD's `estimate_parasitics -global_routing -spef_file estimated.spef` on the corresponding global checkpoint after reading its libraries and wire settings. Use `python tools/load_ratio.py estimated_nom_slow_1p08V_125C.spef actual.spef` with the RCX file from the same netlist. The table uses matching net names, thresholds on estimated wire capacitance in pF, and sorted order statistics at index floor(q times count).

For the separate experiment, use `python tools/physical.py runs/experiment --threads 4 --load-trial runs/omega/inc/01-project-incremental/state_out.json` with the actual step directory from the global run. The optimizer uses 0.000210 pF per µm on Metal2 through Metal4, compared to about 0.000092 in the original estimates. This changes the loads used to place buffers. It does not edit the PDK, alter the clock, or override the extracted timing model. The normal flow keeps its original settings.

The experimental flow reroutes three rounds of load repair, then repairs setup and hold. It buffers the remaining SRAM input slew violations on their individual branches, legalizes the new cells and checks timing again. It removes only nonadjacent internal repeaters between nearby single-load buffer stages. The original driver, final buffer, clocks, delay cells and fanout branches stay intact. The last step reads the resulting database in a fresh OpenROAD process. It stops on placement, antenna, electrical, setup or hold failures. Add `--through timing --snapshots` for detailed routing and extraction with the unmodified PDK. Check the new design against RTL with `make global-gates GLOBAL_NETLIST="$(echo runs/experiment/compact/01-*/*.nl.v)"`.

## Tiny Tapeout precheck

Run precheck on views exported after filler insertion. Use the same final directory for all three inputs. Set `stream` to its absolute path and run from the repository root. The precheck writes its latest results to tt/precheck/reports. Archive them before running another version.

```sh
design=tt_um_ankitraj_interval
out="$(mktemp -d)"
cp "$stream/gds/$design.gds" "$out/$design.gds"
cp "$stream/lef/$design.lef" "$out/$design.lef"
cp "$stream/pnl/$design.pnl.v" "$out/$design.v"
(cd tt/precheck && python precheck.py --gds "$out/$design.gds" --tech ihp-sg13cmos5l)
```

## Separate a memory-library mismatch from a wiring error

Use `python tools/direct_lvs.py --sram-controls runs/library-controls` to test both original IHP SRAM GDS and CDL pairs using the same strict comparison. Each memory runs in its own directory. The command returns a failure if either memory fails. No design cells are present in these two controls.

After a strict full-chip run, use `python tools/boundary_lvs.py runs/device-check/compare/tt_um_ankitraj_interval.lvsdb --negative-control` for a separate comparison. The script reads both sides of the saved KLayout LVS database. It empties the interiors of the two memory masters in memory on both sides, keeps their named pins, and removes newly unreferenced memory internals. It preserves the standard-cell device models and forces the top-level ports to match by name. It accepts SPICE case folding and normalizes bus brackets. It then swaps two address pins on a single in-memory reference instance and requires a failed comparison. It never writes the modified reference back. This diagnostic can establish connectivity at the memory boundaries even when a full comparison stops inside a macro. It cannot clear a device-level LVS failure.
