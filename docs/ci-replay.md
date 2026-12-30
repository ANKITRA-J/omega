# Omega CI replay, 29–30 December 2026

Baseline `84cc8dda0939b5475ac7da4e519b3a29ad94071e`. The [docs run](https://github.com/ANKITRA-J/omega/actions/runs/52501890961) passed.
The [test run](https://github.com/ANKITRA-J/omega/actions/runs/52501890874) and
[GDS run](https://github.com/ANKITRA-J/omega/actions/runs/52501890974) failed on Ubuntu 26.04.
Precheck, gate simulation and viewer depended on GDS and were skipped. The FPGA workflow is manual.
All repeats here ran locally on macOS arm64 in isolated directories. No hosted rerun or deployment took place.

## Status at the local revision

| Stage | First hosted run | Local checks |
|---|---|---|
| Docs | PASS | PASS for validation and PDF |
| Test | FAIL | PASS after `30b8c79` on Icarus 12, including the official test entry point and XML check |
| GDS | FAIL | `2f61b1e` passed the failing repair step and final guides on the hosted database. No fresh sign-off claimed. |
| Precheck, gate test, viewer | SKIP | PASS on the archived layout and netlist only. Deployment was skipped. |
| FPGA | SKIP (manual) | PASS for local build and simulation. No new board run. |

**Release blockers remain.** [Strict device LVS](#device-comparison) and
[VPWR](#supply-geometry-and-diagnostic-ir-drop) fail with the original PDK.
A diagnostic grid solve required altered abstracts. IR drop is unverified.
The [release log](../reports/release-check.md) separates these tests from the earlier checkout.

## What failed

* Test ran the four assembler tests, then failed to compile the reference harness.
  The runner installed Icarus 12.0-3. The upstream 12.0 compiler reproduced the unsupported
  `break` in `verification/lane_tb.v`. Icarus 13 accepted it. Exiting the named block preserves
  the halted sample, the tick order and the timeout outside the loop. Old 13 and patched 12/13
  agreed on 137 programs (41,178 cycles) and 81 timer cases (17,028 cycles). A truncated
  image and a nonterminating jump each still caused a fatal error.
* The initial global route had zero overflow. Step 42, `OpenROAD.RepairDesignPostGRT`,
  sized drivers and legalized inserted buffers. Its internal reroute hit GRT-0232 before
  post-route timing repair, `Project.FinalGuides` or detailed routing could run. The global
  utilization number hides three units of local overflow on Metal3, the only horizontal
  signal layer in this stack. A historical detailed-route restart cannot fix this failure.

### Controlled replay of the runner database

Use the unmodified `GDS_logs` artifact 18137384757 from the GDS run. The downloaded ZIP
SHA-256 was `9d5610eeba13a9e49af6a6fe95f1f9c8687655f60587c97a645c0b9de3bab5cb`.
The step 40 ODB SHA-256 was `f83ff6a4d9ad4cc5b1fc852f0d5d850a3ad544495220bef159d94c61bfcee4f5`.
Rebase only the runner workspace prefix in a **copy** of step 42's `state_in.json` to the
unpacked artifact root. Use a fresh run directory for each trial and the merged IHP configuration
from [the build instructions](build.md). Set `STATE` to the rebased file and `RUN` to a new
absolute directory. In a clean checkout without the CI activation file, use `M3=0.16` for the
control and `M3=0.125` for the treatment.

```sh
mkdir "$RUN"
python -m librelane --pdk ihp-sg13cmos5l --pdk-root "$PDK_ROOT" --hide-progress-bar \
  --run-tag replay --force-run-dir "$RUN" -i "$STATE" -c OPENROAD_THREADS=4 \
  -c "GRT_LAYER_ADJUSTMENTS=0.25 0.25 $M3 0.25 0.0" \
  --from OpenROAD.RepairDesignPostGRT --to OpenROAD.RepairDesignPostGRT src/config_merged.json
```

| Step 42 output | Inserted buffers | Total usage | Metal3 usage | Overflow | Result |
|---|---:|---:|---:|---:|---|
| 16% control | 1,993 | 377,022 / 615,174 (61.29%) | 201,552 / 269,122 (74.89%) | 3 | FAIL, GRT-0232 |
| 12.5% | 1,889 | 354,043 / 623,233 (56.81%) | 195,475 / 277,181 (70.52%) | 0 | PASS |
| Workflow activation, no layer override | 1,889 | 56.81% | 70.52% | 0 | PASS |

The workflow loads the final-guide reserve for the two post-GRT repair steps in its temporary
checkout. The default native flow still uses 16% until final guides. Both profiles keep the
same step IDs, order, gating, timing constraints and congestion checks. To test activation,
run the workflow's plugin creation step, then repeat the command **without** the layer override.
The ODB, DEF and both netlists matched the 12.5% treatment byte for byte. The resulting
ODB SHA-256 was `a3b29514928e8c89f44fdcc566c3741cda8a51952d3a66030e2e4de72c462591`.

Commit `2f61b1e` pins the action to `cb8b42247b1281559588339aa31dc0229e10a273` and
the tools to `c32fff6af67e5c959a4ffdd608e95bfa8bf3b199`. Extending both trials through
`OpenROAD.ResizerTimingPostGRT` and `Project.FinalGuides` gave identical ODB, DEF,
ordinary and powered netlists at all three steps. The final-guide ODB digest was
`78d5a2a0884050d0f3fb415a5235cebb0c36a773a147e70e9702dbea46755ad4`.

### Independent routing attempts

The local native build started at synthesis. After interruption it resumed from its
own first routing snapshot (SHA-256 `d95ef0ef07d0a96a5fbf1cdecda595856bfd909cb7d9309893c319c922c4f5d4`).
The CI-profile trial instead restarted at detailed routing from the timing state
after the repaired runner guides. Set `INPUT` to that step's `state_out.json` or
the native restart state with the ODB field pointing to the native snapshot.
Use four threads for the runner trial and eight for native.

```sh
mkdir "$ROUTE"
python -m librelane --pdk ihp-sg13cmos5l --pdk-root "$PDK_ROOT" --hide-progress-bar \
  --run-tag detail --force-run-dir "$ROUTE" -i "$INPUT" -c "OPENROAD_THREADS=$THREADS" \
  -c DRT_SAVE_DRC_REPORT_ITERS=1 -c DRT_SAVE_SNAPSHOTS=true \
  --from OpenROAD.DetailedRouting --to OpenROAD.STAPostPNR src/config_merged.json
python tools/extracted.py fresh="$ROUTE" --output "$OUT/fresh.csv" --require-clean
```

The native router reached zero markers before inserting 30 antenna diodes. Its
pre-repair ODB digest was `0cc6317415dfdfd206ec6a7dfadc3d11850b5b4469a4a396b8df8ed00fb6f4b4`.
This differs from the required input in [the historical repair](../tools/antenna_jumpers.py).
No historical wire edits were applied to either fresh run.

### Build differences and warnings

* The action used Tiny Tapeout tools `c32fff6` and the LibreLane 3.1.0 Linux container.
  Native used LibreLane 3.1.0, lln-openroad 26.4.post6 (`815563c764`), eight threads
  and routing snapshots. The controlled replay used four threads as on the runner.
  The cloud logs did not establish an OpenROAD commit. Both used IHP CMOS5L PDK
  `e73adb4045731ddec21634146d536380057f6a26` and the same parsed merged configuration.
  Both synthesis logs reported Yosys 0.72 (`fef57373c`), with different compiler builds.
  The mapped designs differed already at synthesis, with 33,129 cells on Linux and
  32,974 locally. The native 16% repair had zero overflow at 57.35% total usage.
  These observations do not isolate the cause of the mapping difference.
* The fallback SDC warning concerns the source of the constraints. The resolved cloud SDC
  still specifies a 16.666 ns period, 0.250 ns uncertainty, 0.95/1.05 derates and fanout 10.
  The post-CTS typical report had zero fanout violations. Setup repair reported +0.057 ns
  against a requested +0.500 ns margin. Neither result establishes extracted closure.
* The PDN reports preceded `Project.ExtendPowerStripes`. The initial VPWR count was 6,372
  shapes and five instances. VGND had 6,160 shapes and four instances. Both reports matched
  between native and cloud. The extension adds 59 full-height stripes per supply over the
  same-layer SRAM ports. Rechecking steps 22 and 40 from the cloud, native step 22 and the
  frozen ODB separately showed VGND connected. **VPWR still fails PSM-0069** with 49
  PSM-0043 obstruction boxes. No unconnected shape reports remained. The boxes intersected
  zero Metal4 drawings on layer 50/0. The SRAM contact check traced all 328 supply port
  centers on 15 macro supply nets. These diagnostics do not establish IR drop.

## Local commands

Use space-free working directories, the [PDK and build setup](build.md) and
[competition dependencies](competition.md). The test suite used Python 3.11.18,
cocotb 2.1.0, Verilator 5.054, Icarus 12.0 and 13.0. For standalone FPGA and proof jobs
the native Yosys executable reported 0.71+post (`5628c1324`). Keep generated evidence
in disposable checkouts, especially the output of `tools/evidence.py`.
Run the historical hash checks before generating new evidence. A development run
of `verification/bench/audit_results.py` correctly rejected the edited testbench with
its old design digest. Both the original checkout and the updated checkout passed
with their own inventories. The archived competition manifest stayed unchanged.

```sh
make test parity mutations lint selftest arty-sim
make competition
make -C test
(cd test && python -m cocotb_tools.check_results results.xml)
make formal equivalence competition-formal
sh formal/bounds/run.sh
sh verification/priority3/run.sh
python verification/priority3/results.py
python verification/meta_check.py
python verification/bench/audit_results.py
python verification/bench/freeze.py
python verification/blind30/replay_raw.py
python verification/blind30/spec_audit.py
python verification/board_audit.py
python verification/board_links_audit.py
sh verification/bench/build.sh
python verification/bench/extra_links_check.py
python verification/bench/extra_concurrent.py
python reports/feed_bench/run.py
python bringup/check.py
make fpga sweep
make ulx3s
python tools/evidence.py --board
python tt/tt_tool.py --pdk ihp-sg13cmos5l --check-docs
python tt/tt_tool.py --pdk ihp-sg13cmos5l --create-pdf
python tools/physical.py runs/base --snapshots
```

Run the [larger campaigns](competition.md#larger-campaigns) in the same scratch tree as
`make competition`. For post-synthesis gates use the step 6 netlist. For global gates
use the netlist after timing repair from the cloud database replay.

```sh
make gates NETLIST="$SYNTH_NL"
make global-gates GLOBAL_NETLIST="$GLOBAL_NL"
```

| Local repeat | Result | Evidence |
|---|---|---|
| Test workflow | PASS | Icarus 12 and 13, four assembler tests, reference interpreter, C++ peer, 13/13 RTL tests per simulator, five matching traces, nine mutation controls, lint, self-test, Arty link/buttons and competition |
| Proofs | PASS | Formal, equivalence to `7f2d7a6`, extra checks and bounds with cover witnesses |
| Full mutation run | PASS | 2,725 killed and 148 proved equivalent in 2,873 variants. No unresolved, invalid or timed-out cases. Both earlier 2,002-row CSVs reproduced exactly |
| Checker controls | PASS | 8/8 forced-acceptance substitutions detected |
| Extended campaigns | PASS | 10,000 containment pairs, 100,000 SPI transactions, 100,005 fabric cycles, 35 bursts, 3,216,531 reference cycles and 3,223,000 with timers |
| Blind-30 | PASS for reproduction | Original 15/30 and 89/123 cases reproduced. Post-disclosure audit 30/30 and 123/123 cases, with 39/39 broken controls rejected |
| Feed and bring-up | PASS | 5,120 synthetic quotes in RTL, 1,024 replies, 305 clocks from the last strobe (2,945 from the first), zero jitter. The host script passed on simulated pins, including all six vetoes. Outputs matched the archives |
| Extra firmware | PASS | Independent HDLC, 1553B and SWD peers and eight matched concurrency pairs in RTL |
| Synthesis and post-GRT gates | PASS | Each passed 13/13 and five trace comparisons on its own netlist |
| Docs | PASS | Official tool validation and datasheet generation with Pandoc 3.8.3 and Typst 0.13.1 |
| Manual FPGA workflow | PASS locally | ULX3S image and timing with nextpnr-ecp5 0.11.1.0.post826, 25 MHz target. Adapter, XC7 synthesis, sweep and historical board log audits also passed. No board programming |

## Separate checks on the archived filled design

The input GDS digest is `70f155b9db61f9bfaaff4f85eb8ef000f6ba2a178b6bdfa9de901a5ba5338ce2`.
All twelve input digests in `reports/final-checks.json` matched. The following results refer
only to those inputs. For a replay, provide the original timing run as `FILLED`, an empty
output parent as `OUT` and the matching Tiny Tapeout tools checkout as `tt`.
Use the IHP submission filenames in a separate working tree.

```sh
top=tt_um_ankitraj_interval
f=build/physical/final
python tools/extracted.py frozen="$FILLED" --output "$OUT/frozen.csv" --require-clean
mkdir -p tt_submission tt/precheck/reports
cp info.yaml "$f/gds/$top.gds" "$f/lef/$top.lef" tt_submission/
cp "$f/nl/$top.nl.v" "tt_submission/$top.v"
(cd tt/precheck && python precheck.py --gds "$PWD/../../tt_submission/$top.gds" --tech ihp-sg13cmos5l)
cp "$f/nl/$top.nl.v" test/gate_level_netlist.v
(cd test && make clean && GATES=yes make && python -m cocotb_tools.check_results results.xml)
python tools/check_metal.py "$f/gds/$top.gds" "$f/def/$top.def"
python tools/check_sram.py "$f/def/$top.def"
make competition-timed
python reports/tt_mux_timing/run.py
for sdf in "$f"/sdf/*/*.sdf; do
    python tools/timed.py "$f/nl/$top.nl.v" "$sdf" --output "$OUT/$(basename "$sdf" .sdf)"
done
```

* **PASS** for 10/10 official prechecks including SG13CMOS5L DRC, and 13/13 official
  gate tests with zero skips. KLayout 0.30.14 matched 45,078 nets to 45,078 metal
  clusters with zero unresolved, split or shared connections.
* **PASS** for the local viewer assets. The Tiny Tapeout OAS conversion preserved
  the top, 338 cells, bounding box and database unit. The PDK property, preview
  and redirect were checked locally. Pages deployment was skipped.
* **PASS** for the original timing records and an independent OpenSTA read of
  netlist, SPEF, libraries and the resolved SDC at 0.250 ns uncertainty.
  Setup/hold in ns were +1.206608/+0.420016 slow, +5.986198/+0.172049 typical
  and +8.527636/+0.016895 fast. No setup, hold, slew, capacitance or fanout violations.
* **PASS** for the three-corner SPI pilot and SPI mode 0 delay sweep. The regenerated
  sweep CSV, log and plot matched the archive byte for byte. The last passing modeled
  round trips were 7,682 / 9,410 / 10,464 ps (slow / typical / fast).
  This is simulated host SPI, with no measurement of a shuttle mux.

### Physical failures and independent diagnostics

A direct continuation of the standard Classic flow from a copy of the archived timing
state **failed** at `OpenROAD.IRDropReport` on VPWR. The documented independent
[export](build.md#replaying-the-two-antenna-changes) from the same state produced
an identical LEF. The exported GDS had SHA-256
`63cfc8260de26cad58171198ebc92a76390939f71c7723bf1369e0e9871b54dd`.
Only timestamps differed in 339 BGNLIB/BGNSTR records. All other bytes matched.
This export used the archived placement and routing. It cannot establish a new build.

On that export the standalone remaining steps from `Odb.CheckDesignAntennaProperties`
through `Misc.ReportManufacturability` completed, including Netgen and the four timing
checkers. The inherited configuration leaves inline Magic and KLayout DRC and XOR off
and makes Magic illegal overlaps nonfatal. Magic reported 134 overlaps of `obsm4`
and `metal4`. Scaling its feedback boxes by 0.005 µm and taking their union gave
49 regions covering 842.6628 µm², exactly the OpenROAD VPWR regions (zero area difference
in either direction). Each box lies inside an SRAM LEF Metal4 obstruction. Counts by
imem0–3 and trace_mem were 9, 7, 7, 9 and 17. The same conflict appeared at final
guides on the repaired cloud database. These runs retained every LEF keepout.

Run each strict comparison separately and inspect its result even if the PDK driver
returns zero. The full-chip and both SRAM-only comparisons below **failed**.
The three new KLayout LVS databases all showed one `res_metal1` versus one
`LVSRES` in `RSC_IHPSG13_CDLYX1_DUMMY`. The boundary-only comparison matched
57 circuits and detected the deliberately swapped address pins. Netgen's result
and this boundary diagnostic leave the [device-level issue](../BUGS.md) open.

```sh
python tools/direct_lvs.py "$f/gds/$top.gds" "$f/odb/$top.odb" "$OUT/strict"
python tools/boundary_lvs.py "$OUT/strict/compare/$top.lvsdb" --negative-control
python tools/direct_lvs.py --sram-controls "$OUT/controls"
```

### CI-only SRAM `OBS` gap trim (why older builds passed and what stays open)

The official Tiny Tapeout CMOS5L SRAM example passed `gds` on 5 November 2026 before
OpenROAD 26Q4 (`LibreLane 3.1.0.dev6+`) began flagging power stripes against every master
`OBS` rectangle minus pins (`PSM-0043` -> `PSM-0069`). In addition, the default Tiny
Tapeout `gds` workflow runs Netgen (black-boxing SRAM macros, matching our boundary LVS
result of 57 circuits and 45,151 nets with the address-swap negative control), not strict
KLayout device-level LVS inside the unmodified SRAM macros.

To keep `OpenROAD.IRDropReport` enabled in CI rather than disabling the check,
`librelane_plugin_placement.py::cut_supply_gap_obs()` runs only via `activate_ci_profile()`
in `.github/workflows/gds.yaml`. In generated copies under `runs/.../ci_lef/`, it subtracts
only the horizontal `x` span of `USE POWER` pin columns (`VDD!` ending at `38.825 µm` and
`VDDARRAY!` starting at `45.465 µm`) from `Metal4` `OBS` rectangles bridging that gap
(`y = 39.085..45.205 µm`, zero `Metal4` drawing, pin or `Via3` underneath). Verified locally
against the PDK abstracts at `e73adb4045731ddec21634146d536380057f6a26`:

* `RM_IHPSG13_1P_256x16_c2_bm_bist.lef`: `16` cuts, `275.1552 µm²` (`16 × 2.81 × 6.12 µm`).
* `RM_IHPSG13_1P_512x32_c2_bm_bist.lef`: `32` cuts, `550.3104 µm²` (`32 × 2.81 × 6.12 µm`).
* Only `y = 39.085..45.205 µm` `OBS` lines changed; `PIN` sections and all other layers
  matched verbatim; idempotent (`0` cuts on second pass); negative controls shifting
  `45.465 -> 49.465` or changing `USE POWER` to `USE SIGNAL` produced `0` cuts.
* `activate_ci_profile()` preserved all `81` `Classic` step IDs and gating rules.

This change leaves `src/`, `spec/`, `src/config.json`, the PDK files, the frozen GDS
(`70f155b9…`), and native replays untouched. On GitHub Actions (`11d9c75`, runs
[`52616370304`](https://github.com/ANKITRA-J/omega/actions/runs/52616370304),
[`52616370339`](https://github.com/ANKITRA-J/omega/actions/runs/52616370339) and
[`52616370422`](https://github.com/ANKITRA-J/omega/actions/runs/52616370422)), all **6/6 jobs
passed**: `docs`, `test`, `gds` (`4h 09m`, `0` routing DRC errors, `PSM-0040` connected on
both rails, `VPWR` worst `0.215 mV` / avg `0.039 mV`, `VGND` worst `0.226 mV` / avg `0.038 mV`),
`precheck` (`12m 44s`), `gl_test` (`22m 45s`, `TESTS=13 PASS=13 FAIL=0 SKIP=0`), and `viewer`
([live GDS viewer](https://ankitra-j.github.io/omega/)). These hosted CI metrics belong to the
cloud build, separate from the archived local `70f155b9…` GDS.

On [IHP-Open-PDK #239](https://github.com/IHP-GmbH/IHP-Open-PDK/issues/239) and open
[PR #1121](https://github.com/IHP-GmbH/IHP-Open-PDK/pull/1121), maintainer `sergeiandreyev`
noted (1 November 2024) that the SRAM macros passed commercial LVS, and confirmed (27 October 2026)
both the `BITKIT_CELL` metal-type bug and the `lvsres` width mismatch (`0.20 µm` drawn vs
`0.26 µm` CDL, also affecting CMOS5L) as upstream bugs to be fixed (`PR #1121`). A 22 November
2026 comment on `#239` also notes (on byte-identical `512×32` files) that the supplied SRAM
fast `.lib` is characterized at `−55 °C` while CMOS5L logic/I/O fast `.lib` is `−40 °C`
(both `1.32 V`). The unmodified-LEF `VPWR` failure (`PSM-0069`) and the stricter KLayout SRAM
findings remain openly recorded pending upstream updates; none of these failures arises from
Omega's own logic, wiring, or timing.

## What the SRAM diagnostics establish

These are local experiments on disposable copies. The shipped PDK, frozen layout and
original failure records are unchanged. **Strict device LVS and VPWR connectivity
still fail. IR drop and electromigration have no sign-off.**

### Device comparison

The original deck reported a resistor-class mismatch and skipped its parent comparisons.
The scratch check loaded each new KLayout 0.30.14 LVS database, expanded the SRAM
logic into its parents and compared primitive devices without black-boxing any cell.
It mapped `res_metal1`, `res_metal2` and `res_metal3` to `LVSRES`, keeping both
terminals, length and width. The CDL supplies dimensions but no numerical R. The
comparer therefore used L and W as primary parameters and retained the extracted R
as a secondary value. It allowed only numerical roundoff (10⁻⁹ µm), with no fit to
the measured discrepancy. Named ports were paired by name with SPICE case folding
and bus delimiter normalization. All 45 chip ports and all 109 and 191 named SRAM
ports were present on both sides within the chip. Standalone layout extraction
reported 144 and 258 pins against 109 and 191 in CDL. Every named CDL pin was
paired. The extra layout pins remain a separate difference. The KLayout search
used maximum branch complexity 8 and depth 20 for the symmetric arrays.

| Input | Unmodified deck | Scratch class aliases | Decisive geometry check |
|---|---|---|---|
| 256×16 SRAM | FAIL | FAIL | 4,224 paths at 0.6 µm and 4,032 at 1.2 µm differ in width |
| 512×32 SRAM | FAIL | FAIL | 16,640 paths at 0.6 µm and 16,256 at 1.2 µm differ in width |
| Full chip | FAIL | FAIL | Four 256×16 instances and one 512×32 instance carry these mismatches |

The dimension counts alone rule out a strict match. In the extracted memory arrays,
the affected Metal2 and Metal3 resistors are **0.20 µm** wide. The CDL specifies
**0.26 µm**. The same mismatch appears in the standalone and full-chip extractions.
An independent geometry check intersected GDS resistor markers (datatype 29)
with the drawing on each layer (datatype 0). It found 8,192 Metal2 and 4,096
Metal3 rectangles of size 0.20 × 0.60 µm in the small master and 32,768 and
16,384 in the large one. These counts agree with the table when each 1.2 µm
path is counted as two segments. The 0.26 µm rectangles were counted separately.
This is a real library-view discrepancy. Its electrical significance requires
confirmation from the library owner.

The comparison used the prepared netlists in the databases. The deck enabled
`simplify` even though its separate `combine_devices` option was off. A list of
unmatched devices from a graph search need not count distinct physical defects.

* The isolated three-device `RSC_IHPSG13_CDLYX1_DUMMY` matched with the alias rule.
  Its 0.60 × 0.26 µm Metal1 resistor gives 0.253846 Ω at 0.110 Ω/square.
  The same checker rejected a 1 nm increase in W, a 1 nm increase in L and moving
  the Z terminal to VSS. Restoring the original dimensions restored the match.
* `CINVX2`, `CINVX8`, `FILLCAP4` and `FILLCAP8` are instantiated. The four
  `RSC_IHPSG13_` cells occur as separate circuits only on the reference side.
  The 256×16 reference contains 61, 8, 123 and 73 instances respectively. The
  512×32 reference contains 114, 9, 213 and 89. After expansion the two sides
  agreed on MOS type and size counts (31,000 and 110,306 devices per master).
  Counting the corresponding local inverter and cross-coupled capacitor patterns,
  including other instances with the same dimensions, gave 108/9/123/73 and
  177/10/213/89 on both sides. These checks found no missing pattern. They do
  not establish a unique global pin mapping.
* The full-chip extraction contains two 3.6 × 0.26 µm Metal1 devices in the
  512×32 master (`R$4771` and `R$4807`). The CDL's high and low delay paths
  each contain six untapped 0.6 × 0.26 µm segments. Grouping only degree-two
  internal series connections for a separate diagnostic gave matching endpoint
  transistor signatures, 3.6 µm total length and 1.52308 Ω per path. Flattening
  alone leaves different device counts. The strict comparison did not replace
  six resistors with one.

### Supply geometry and diagnostic IR drop

Both SRAMs have a 6.12 µm obstruction band at local y = 39.085–45.205 µm.
In the pinned SRAM LEFs, the following one-based ranges cover the relevant
Metal4 declarations. The OBS ranges include the layer line.

| Master | VSS! | VDD! | VDDARRAY! | Metal4 OBS |
|---|---:|---:|---:|---:|
| 256×16 | 146–230 | 231–315 | 316–384 | 2351–2408 |
| 512×32 | 146–294 | 295–443 | 444–576 | 4173–4278 |

The supply pin names distinguish the support-logic supply from array power.
At split columns VDD! ends at 38.825 µm and VDDARRAY! starts at 45.465 µm.
The OBS lies between them with 0.26 µm clearance on either side. Other columns
contain continuous VSS! or VDD! rails. Omega connects both positive supplies to VPWR.
A full-height stripe bridges the split and crosses a real LEF routing restriction.

A recursive scan of all 27 GDS layer/datatype pairs per master found 17 with area
in the band and 13 in the actual crossing rectangles. Metal1–3, contact, Via1,
Via2, active, poly, pSD, Metal1/2 pins and boundary shapes occur at crossings.
Metal4 drawing and pins, Via3, text origins and resistor markers do not. Metal4
and Via3 elsewhere in the band fell entirely on continuous supply columns.
This locates the abstract restriction between distinct supply domains. Geometry
alone cannot establish the library author's intent or authorize its removal.

For a paired experiment, read the same frozen DEF twice with the same technology,
cell and pad LEFs. In the second copy subtract just the flagged rectangles from
the two SRAM masters' Metal4 OBS, preserving all PIN rectangles. Mirrored placements
gave 11 distinct cutouts in the 256×16 master and 17 in the 512×32 master.
Both DEF round trips produced identical bytes. Original abstracts reproduced the
VPWR failure. VGND passed both times. VPWR passed only with the edited abstracts.

The diagnostic ran `OpenROAD.IRDropReport` on the second database with the archived
nominal SPEF, typical libraries (1.20 V, 25 °C), 16.666 ns clock and a vectorless
input activity of 0.1 transitions/clock at 50% duty. OpenSTA estimated 23.822 mW
including the SRAM models. The grid solve used `-source_type BUMPS -enable_em`
with default source settings and no measured pad voltages or package model.

| Rail | Worst spatial drop or rise | Mean | Peak horizontal Metal1 current | Estimated rail density |
|---|---:|---:|---:|---:|
| VPWR | 0.244 mV | 0.0398 mV | 20.31 µA | 11.54 kA/cm² |
| VGND | 0.236 mV | 0.0391 mV | 21.51 µA | 12.22 kA/cm² |

Density divides the largest absolute horizontal Metal1 segment current by the
0.44 µm DEF rail width and 0.40 µm technology LEF thickness at that segment.
These are spatial maxima for one static model. They do not bound via current
density, transient droop, other corners or lifetime. No diagnostic edit entered
the routing flow. The CMOS5L template uses Metal4 for power. Its [precheck rule](https://github.com/TinyTapeout/tt-support-tools/blob/c32fff6af67e5c959a4ffdd608e95bfa8bf3b199/precheck/tech_data.py#L225-L229)
forbids TopMetal1 drawing, pin and label layers. No bridge or experimental branch
was made.

### Remaining warnings

The frozen route passed independent DRC and timing. That limits the impact of
some warnings on this checkpoint. It does not settle the risk on a new route.

| Observation | Interpretation |
|---|---|
| 96 DRT-0418 | imem1 at x = 295.60 µm has 46 affected terms and imem2 at 1149.84 µm has 50. A geometric x-only test at multiples of the 0.48 µm Metal2 pitch put 16/46 and 50/50 flagged rectangles on a track. No placement was changed. |
| Seven DRT-0349 | Unsupported LEF58 enclosure entries without CUTCLASS occurred on Cont (1), Via1 (2), Via2 (1), Via3 (1) and TopVia1 (2). The frozen GDS passed independent DRC. Fresh routing still needs its own check. |
| Two RSZ-0062 | Post-CTS and post-GRT repair both targeted +0.500 ns. The cloud post-CTS estimate was +0.057 ns. The repaired post-GRT setup pass ended at −0.179 ns before hold repair. Neither constitutes extracted timing. |
| Two precheck skips | The CMOS5L deck skipped NBL rules for forbidden nBuLay and AFil.e for forbidden TRANS. The forbidden-layer checks ran. All ten precheck test cases passed on the frozen GDS. |
| 155 mapped cells | Linux mapped 155 more cells than macOS. This is a repeatability difference, with no demonstrated single cause. |
