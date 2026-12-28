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

The default run starts with DELAY 2 synthesis and uses the Classic sequence through post-route static timing. The project extends the power stripes over the five SRAMs and gives global placement a uniform routing reserve. Placement targets 58% density. The Metal2 through Metal4 estimates use 0.000515 kΩ/µm and 0.000210 pF/µm for every corner starting at placement. Both signal and clock wire estimates use Metal3. The placer reserves 25% of routing capacity. At global routing the adjustment stays at 25% except on Metal3, where it is 16%. Metal3 is the only horizontal layer in the Metal2 to Metal4 signal stack. A uniform 25% reserve at routing left 1,183 overflow units on Metal3. The design repair stage limits wire length to 360 µm and uses 35% slew and 30% capacitance margins. Global antenna repair uses a 20% margin. After sizing, Project.FinalGuides runs native global routing on the unchanged cells. Only the Metal3 reserve changes, from 16% to 12.5%. This lets the router shorten detours at the center of the tile. The final guides are also the output of `--through global`. Both timing resizers use 0.06 ns hold margin and 0.5 ns setup margin. Sign-off uses the PDK's RCX rules and the extracted SPEF.

The default timing run writes a three-corner CSV before enforcing the clock, electrical, antenna and routing criteria. Keep each experiment in a separate directory. For DELAY 4 the launcher excludes the pad library from synthesis because ABC otherwise selects a chip-level output pad as an internal buffer. The PDK itself stays unchanged. The following commands stop at global routing, test another mapping strategy, or include the remaining Classic steps respectively. The final command needs KLayout, Magic and Netgen on PATH.

```sh
python tools/physical.py runs/global --through global
python tools/physical.py runs/d4 --strategy 'DELAY 4' --snapshots
python tools/physical.py runs/full --through finish --snapshots
```

### Replaying the two antenna changes

The recorded run resumed detailed routing from the saved iteration 13 database after an interruption. It finished with zero markers. At that point the default diode repair added two pins to `engines[1].cpu.period[0]` and one to `uio_out[1]`. Each net already had eight sinks including external ports. The [jumper script](../tools/antenna_jumpers.py) starts from the completed route **before** those diodes. It verifies the input database and both output hashes. A fresh run may have a different route. In that case inspect its antenna and fanout reports before making any changes.

Use the original detailed-routing directory with its `state_out.json` and accessible input views. Set `route` to that directory. Use the merged configuration generated above, a path without spaces and new output directories.

```sh
python tools/antenna_jumpers.py "$route/tt_um_ankitraj_interval.odb" runs/seed
mkdir runs/repaired
python -m librelane --pdk "$PDK" --pdk-root "$PDK_ROOT" \
  --run-tag repaired --force-run-dir "$PWD/runs/repaired" \
  -i "$PWD/runs/seed/restart.json" -c OPENROAD_THREADS=8 \
  -c "GRT_LAYER_ADJUSTMENTS=0.25 0.25 0.125 0.25 0.0" \
  -c DRT_SAVE_DRC_REPORT_ITERS=1 -c DRT_SAVE_SNAPSHOTS=true \
  --from OpenROAD.DetailedRouting --to OpenROAD.STAPostPNR src/config_merged.json
python tools/extracted.py filled=runs/repaired --output runs/filled.csv --require-clean
```

The intermediate database is a routing input with an undersized Metal2 gap. Rerouting is essential. OpenROAD replaced the short engine jump with a Metal4 segment and retained the output jump. The completed route before diode insertion had the same unpowered netlist hash as the [sized design](../reports/guides.json). No buffers, clocks, constraints or RTL were edited for this recovery.

Continue only after the extracted check passes. Export directly from the saved timing state.

```sh
mkdir runs/export
python -m librelane --pdk "$PDK" --pdk-root "$PDK_ROOT" \
  --run-tag export --force-run-dir "$PWD/runs/export" \
  -i "$PWD"/runs/repaired/*-openroad-stapostpnr/state_out.json \
  -c OPENROAD_THREADS=6 --from Magic.StreamOut --to Magic.WriteLEF src/config_merged.json
python tools/signoff.py runs/repaired runs/checks --streams runs/export
```

## Gate-level replay

```sh
make gates NETLIST="$(echo runs/omega/physical/*-yosys-synthesis/tt_um_ankitraj_interval.nl.v)"
make global-gates GLOBAL_NETLIST="$(echo runs/omega/physical/*-openroad-resizertimingpostgrt/tt_um_ankitraj_interval.nl.v)"
python tools/evidence.py --global-gate
```

The evidence command expects `make parity fpga` and both gate replays to have finished. It reads the XML from each run and refuses mismatched trace hashes or skipped tests. The local checkout caches the unpowered netlists under build/synth and build/physical. The tests use the matching functional standard-cell and IHP SRAM models. Routed delay testing needs SDF and timing-aware models.

## SRAM power diagnostics

The first PDN check runs before the stripe extension. Inspect the final ODB separately using `read_db` and OpenROAD's `check_power_grid -net VGND` and `check_power_grid -net VPWR`. Run these checks separately because a failure stops the interpreter. Save the VPWR messages to a file, then run the checks below.

```sh
python tools/metal_check.py reports/power-warnings.log
python tools/check_sram.py runs/omega/physical/*-openroad-resizertimingpostgrt/tt_um_ankitraj_interval.def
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

After running the physical flow, collect the three corners with `python tools/extracted.py routed=runs/full/physical`. It checks that the SPEF and SDF originate in the RCX and post-route STA steps of that run. Use multiple name=directory arguments to keep several checkpoints in the table. This command writes reports/extracted.csv by default. Pass `--output` for a separate file.

Run `python tools/direct_lvs.py "$stream/gds/$design.gds" "$stream/odb/$design.odb" runs/device-check` to generate a powered CDL with the standard cells and full SRAM transistor descriptions and run the PDK KLayout deck in deep mode. Use a new directory each time. Source CDL bus brackets are normalized and byte-identical duplicate subcircuits are included once. The resistor models and strict port comparison are left in place. Inspect the comparison report even when the PDK's launcher exits successfully.

### Reading the propagated clock report

The LibreLane 3.1.0 copy used here assigns `is_virtual` inside the `is_propagated` branch of `scripts/openroad/sta/corner.tcl`. This leaves the text header in `clock.rpt` reporting a virtual, unpropagated clock. The separate `unpropagated.rpt` queries the actual OpenSTA property and must be empty. Check the clock source and `set_propagated_clock` in the resolved SDC, then verify both clock trees in the expanded timing paths. The [fast hold report](../reports/final-min.rpt) shows the leaf buffers, extracted wire delays, uncertainty and reconvergence adjustment. The local flow leaves the clock property and timing model unchanged.

## Wire load experiment

The first route had substantially higher capacitance than the global estimate. Capture the latter with OpenROAD's `estimate_parasitics -global_routing -spef_file estimated.spef` on the corresponding global checkpoint after reading its libraries and wire settings. Use `python tools/load_ratio.py estimated_nom_slow_1p08V_125C.spef actual.spef` with the RCX file from the same netlist. The table uses matching net names, thresholds on estimated wire capacitance in pF, and sorted order statistics at index floor(q times count).

The earlier post-route buffering experiment and its exact run instructions are preserved at revision `0dfee4e`. That experiment used a different flow. Its global estimates cannot be substituted for timing from the current routed layout.

## Tiny Tapeout precheck

Run precheck on views exported after filler insertion. Use the same final directory for all three inputs. Set `stream` to its absolute path and run from the repository root. The precheck writes its latest results to tt/precheck/reports. Archive them before running another version.

```sh
design=tt_um_ankitraj_interval
out="$(mktemp -d)"
cp info.yaml "$out/info.yaml"
cp "$stream/gds/$design.gds" "$out/$design.gds"
cp "$stream/lef/$design.lef" "$out/$design.lef"
cp "$stream/pnl/$design.pnl.v" "$out/$design.v"
(cd tt/precheck && python precheck.py --gds "$out/$design.gds" --tech ihp-sg13cmos5l)
```

## Separate a memory-library mismatch from a wiring error

Use `python tools/direct_lvs.py --sram-controls runs/library-controls` to test both original IHP SRAM GDS and CDL pairs using the same strict comparison. Each memory runs in its own directory. The command returns a failure if either memory fails. No design cells are present in these two controls.

After a strict full-chip run, use `python tools/boundary_lvs.py runs/device-check/compare/tt_um_ankitraj_interval.lvsdb --negative-control` for a separate comparison. The script reads both sides of the saved KLayout LVS database. It empties the interiors of the two memory masters in memory on both sides, keeps their named pins, and removes newly unreferenced memory internals. It preserves the standard-cell device models and forces the top-level ports to match by name. It accepts SPICE case folding and normalizes bus brackets. It then swaps two address pins on a single in-memory reference instance and requires a failed comparison. It never writes the modified reference back. This diagnostic can establish connectivity at the memory boundaries even when a full comparison stops inside a macro. It cannot clear a device-level LVS failure.

## Check a single candidate

Run `python tools/signoff.py runs/full/physical runs/checks` from the checkout with the IHP environment active. For a separate export from the same timing state, pass `--streams` and the export run directory. The checker verifies the filled netlists, ODB and DEF through extraction, timing and export. When a reporting step rewrites a view in another directory of the same run, the checker requires identical SHA-256 hashes. It also requires a fresh post-route antenna check. The three timed replays run alongside the layout checks. Each builds its own boot ROM and writes a separate log, annotated netlist and simulation executable. The tool retains a manifest of the input hashes, precheck results, detailed logs, all three delay runs and the rendered layout. It exits with failure when the device-level comparison fails, even if the boundary check matches. A saved routing iteration is diagnostic and cannot replace a completed extraction.
