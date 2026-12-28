# Evidence for Omega

These records cover simulation, extracted ASIC timing and remote Arty A7 hardware runs on the four-engine design. [Source hashes](design.sha256) identify the tested RTL, firmware, tools and verification inputs. The single-engine Interval reports belong to a separate build.

**[Final 60 MHz results](#filled-delay-2-route-at-60-mhz)** · [Layout](final-layout.png) · [Verification inputs and results](final-checks.json) · [Release blockers](../BUGS.md)

## Firmware and verification extension

[Application matrix and saved logs](competition/README.md) · [Reproduction](../docs/competition.md) · [Evidence hashes](competition/evidence.sha256)

The new experiments retain the silicon inputs of `554737d`. They include four-engine fault isolation, 256-byte generated bursts and [additional SPI propagation-delay coverage](competition/timed.log) on the filled layout. The original eight-byte burst and physical reports below remain the baseline. The [Blind-30 archive](blind30/README.md) retains 15/30 under the original timing windows and 30/30 under the post-disclosure public-contract audit. The [checker audit](meta-check.txt) reports all eight forced-acceptance trials. See [open issues](../BUGS.md) for remaining limits.

## Functional checks

| Check | Result |
|---|---|
| Icarus with IHP memory models | 13 of 13 passed |
| Verilator with IHP memory models | 13 of 13 passed |
| Icarus with the FPGA SRAM adapter | 13 of 13 passed |
| Icarus with unpowered CMOS5L synthesis gates | 13 of 13 passed |
| Icarus with unpowered CMOS5L gates after the last global-route repair | 13 of 13 passed |
| Assembler | Four tests passed, including round trips of all 65,536 instruction words |
| Icarus and Verilator lint | Both completed |
| Formal | Guard, FIFO, host, temporal and isolation groups passed at depth 7. The loader passed at depth 10 |
| Two-state equivalence | Engine, guard and queue matched the first Omega revision at shared state |
| Negative controls | All nine injected defects detected in temporary source copies |

[Pin test results](simulation.csv) and [trace digests](parity.csv) cover five configurations. All 23,606 output-change records agree. Both gate replays used zero-delay cell models. The 20 ns testbench clock is a simulation convention. Neither replay establishes silicon frequency. The assembler permits reserved encodings as literal words.

- [Adaptive transfer](adaptive.csv) checks seven rates from 64 to 6,250 clocks per UART bit. [Bridge](bridge.csv) records the separate interval relay test.
- [Fault capture](audit.csv) has 15,556 samples. The [C++ decoder](peer.txt) recovered all four transfers and observed the veto at cycle 7,131.
- [Burst](burst.csv) covers an eight-byte stream after one training byte. E2 accumulates a CRC of the input queue. E3 computes a second CRC from the returned SPI pad levels. Only the second checksum changes when return bit 19 is inverted. The host compares them.
- [Readback sweep](sweep.csv) covers 64 single-bit errors at 64 through 127 clocks per bit and eight clean bursts between 48 and 6,250 clocks per bit. Each position was tested at one rate. These are additional Verilator runs.
- [Instruction model](reference.txt) checks 137 programs and 41,178 cycles on a single lane. The oracle interprets the generated assembly independently of the hardware fetch sequence. Only the RTL side consumes the assembler's output. The model checks 32 operations, stalls, deadlines and selected faults. It excludes codec execution, queue backpressure, pause and dynamic inputs. Four negative controls change a branch threshold, stack check, slew limiter or register source.
- [Proof transcript](formal.txt) includes a FIFO scoreboard tracking an arbitrary bit of each accepted token. The host proof starts at the synchronized input and checks framing, a reflected CRC recurrence and update conditions. The host cover exercises a bad short frame. Complete 48-bit transfers are exercised in simulation.
- The temporal proof checks low duration, pulse width, turnaround and forced release for an arbitrary pin under fixed rules. The two-copy guard proof checks that varying the three other lanes leaves an owner's outputs, counters, veto and fault reason unchanged when its own inputs stay equal.
- The loader proof checks that the protocol pads are inactive before launch, clear releases them, sealing locks pin rules and a bad load blocks a new launch. Decoded frames, the digest and SRAM read data are arbitrary. Only the host's mutual exclusion of valid and bad is assumed. The cover phase alone uses [directed frames](../formal/loader-cover.smtc) to reach both a load error and an active output. This is a control-path proof. It does not verify firmware correctness or the full SPI data path.
- [Equivalence](equivalence.txt) compares next-state vectors and outputs against Git revision 7f2d7a6. The engine comparison assumes the fast stop equals a nonzero fault code. The guard proof checks that identity. [Mutation results](mutations.txt) include substituting the internal MOSI drive for the pad sample.

## FPGA

The [pi3 board archive](board/README.md) records 1,309/1,309 valid eight-byte bursts and 27/27 out-of-range rejections on the physical Pi to Arty link. The [veto wrapper](board/veto_wrapper/) passed 12/12 cases with on-FPGA peers. Use the [current guide](../docs/arty.md) for scope and replay. The last planning note in the archived board README is historical and predates integration. For this archive only, run `(cd reports/board && shasum -a 256 -c evidence.sha256)` from the repository root.

The [standalone ULX3S image](ulx3s.json) includes the test fixture and all four engines. With seed 1, nextpnr reports 36.05 MHz at a 25 MHz constraint for the 85F speed grade 6 target. It uses 14,658 combinational sites, 3,656 flip-flops, seven DP16KD memories and one multiplier. The [fixture replay](selftest.txt) also checks the synchronized board buttons and latched result LEDs. The [board guide](../docs/fpga.md) explains the demo and its limits. This ULX3S result covers implementation and simulation only.

The [Arty A7 standalone](arty.json) and [Arty A7 external link](arty-link.json) images target the 35T. The openXC7 flow derived 100 MHz at the PLL input and 25 MHz at the fabric clock. The final estimates were 43.96 MHz and 50.05 MHz respectively. Both reports preserve the missing measured clock-tree delay warning. The [pin test](arty-sim.txt) checks the actual RTL for the two board wrappers with a functional PLL model. The external harness checks MISO release, observes 64 outgoing SPI bits per transaction and sends two distinct UART payloads. See the [board guide](../docs/arty.md) for pin directions, safeguards and tool versions.

The separate [XC7 synthesis](xc7.rpt) maps the core without the fixture to five RAMB18E1 blocks, 3,450 FDRE/FDSE flip-flops, one DSP48E1 and an estimated 6,501 logic cells. Those numbers do not represent a routed XC7 board.

## Filled DELAY 2 route at 60 MHz

The four-engine design meets the 16.666 ns target with a propagated clock, 0.25 ns uncertainty and 0.95 early / 1.05 late derates. The [extracted data](extracted.csv) rows marked `final` use the filled database with 44,552 filler and decoupling cells, 63 antenna diodes and 45,076 extracted nets. Slow setup improved by 8.612062 ns from the first route without an RTL change. The smallest margin is **16.895 ps of fast hold slack**.

| Extracted corner | Setup slack (ns) | Hold slack (ns) | Setup / hold failures | Slew | Capacitance | Fanout |
|---|---:|---:|---:|---:|---:|---:|
| nom_slow_1p08V_125C | +1.206608 | +0.420016 | 0 / 0 | 0 | 0 | 0 |
| nom_typ_1p20V_25C | +5.986198 | +0.172049 | 0 / 0 | 0 | 0 | 0 |
| nom_fast_1p32V_m40C | +8.527636 | +0.016895 | 0 / 0 | 0 | 0 | 0 |

The [slow setup path](final-max.rpt) and [fast hold path](final-min.rpt) include the routed clock paths. The fast corner uses the PDK's −40 °C standard cells and the specified −55 °C fast SRAM models. Each STA run listed 73 outputs without parasitics. All 73 are unconnected outputs of clock-load cells. The count of unannotated connected nets after filtering was zero in every corner, with zero partially annotated drivers.

### Verification of the filled layout

The [read-only derating check](board/sta_derate_check/README.md) confirmed 0.95/1.05 early/late factors and 0.250 ns clock uncertainty. The 0.100 ns hold comparison changes fast hold slack from +0.016895 ns to +0.166895 ns. The original constraint remains in force.

The [checkpoint manifest](final-checks.json) binds the two netlists, DEF, ODB, LEF, layout image, project metadata, extracted SPEF and all three SDFs to one filled GDS. The GDS has SHA-256 `70f155b9db61f9bfaaff4f85eb8ef000f6ba2a178b6bdfa9de901a5ba5338ce2`.

| Check | Result | Coverage |
|---|---|---|
| [Tiny Tapeout precheck](final-precheck.xml) | 10/10 passed | Includes SG13CMOS5L KLayout DRC, zero-area, labels, pins and boundary |
| [Metal connectivity](final-metal.txt) | Passed | 45,078 named nets, 45,078 distinct clusters, 322,307 probes. Zero unresolved points, split nets or shared clusters |
| [SRAM-boundary LVS](final-boundary.txt) | Match | 57 circuits, 45,151 top-level nets and 68,390 instances. Swapping two address pins on IMEM0 made the comparison fail |
| [Timed burst replay](timed-final.txt) | Passed in all three corners | Clean and corrupted readback at 16.666 ns. Each replay used 97,473 interconnect delays, 96 SRAM delays and 138,217 standard-cell paths |
| [Strict device-level LVS](final-lvs.json) | **Failed** | 80 circuit pairs matched. The dummy delay cell did not match. Four reference-only circuits were flagged. The two memories and top-level comparison were skipped |
| [Power grid](power-warnings.log) | VGND passed, **VPWR failed** | 49 flagged SRAM obstruction boxes. No intersection with source SRAM Metal4 drawing geometry |

The LVS and DEF net counts differ because KLayout simplifies device circuits while the metal check follows named DEF nets, including both supplies. The boundary comparison removes only the memory interiors. Both [standalone memory controls](sram-controls.json) reproduce the resistor mismatch in `RSC_IHPSG13_CDLYX1_DUMMY` and the four reference-only circuits. These results leave strict device LVS open. The top-level power checks on the filled layout reproduced the earlier [SRAM contact table](sram-contacts.csv) and all 49 VPWR warnings. Independent metal connectivity does not verify voltage drop.

Each burst took 55,945 cycles. All corners emitted the same SPI payload `00ff55aa8101fd73`. Clean readback matched the source CRC `d1f173d7`. Flipping the return bit changed the readback CRC to `67b0b9e0`. Icarus checks propagation delays in this test. Setup and hold come from static timing analysis.

![KLayout rendering of the filled four-engine Omega design and five SRAM macros](final-layout.png)

The local archive under `build/physical/final` contains the verified inputs and raw reports. Its GDS is `gds/tt_um_ankitraj_interval.gds`. The large binary views and full LVS database stay outside Git. The repository tracks the rendering, hashes and compact reports.

### Routing and antenna repair

The [sized netlist](guides.json) reached zero detailed-route markers after a restart from pass 13. The default antenna repair added pins to two nets already at eight loads. [Two local layer changes](../tools/antenna_jumpers.py) seeded another detailed route. OpenROAD retained the output jump on `uio_out[1]` and resolved the spacing on `engines[1].cpu.period[0]` by routing a span on Metal4. The netlist before diode insertion still matched the tested global netlist byte for byte.

The router added 33 diodes to the 30 already present. The subsequent DRC counts fell from 951 to 357, 253, 11, 3, 3 and zero. Both remaining repair iterations found zero antenna violations and finished with zero router markers. A separate antenna check after fill found zero violating nets and pins. Removing just the added 33 diode and 44,552 filler and decoupling instance lines from a comparison copy of the unpowered netlist reproduced the 13-test global netlist exactly. All physical cells remain in the sign-off files.

## Earlier 60 MHz experiments

The active Classic flow applies the calibrated RC model before placement repair, CTS and timing repair. The previous late optimization steps were retired. The required timing result is nonnegative extracted setup and hold slack in all three corners, with zero setup, hold, slew, capacitance, fanout, routing and antenna violations at 16.666 ns. The [placement comparison](placement.json) records two synthesis strategies on the unchanged four-engine RTL. DELAY 4 needed 617,878 µm² of standard cells. It had 3,075 units of overflow even with the horizontal Metal3 reserve reduced to 10%. DELAY 2 used 489,229 µm². A uniform 25% reserve left 1,206 units of overflow. Keeping the placement at that reserve and allowing 16% reserve on Metal3 during routing cleared the overflow. Both hold margins are 0.06 ns.

The DELAY 2 route before **post-route** antenna repair reached zero router markers at iteration 14. Its gate netlist has the same SHA-256 as the 13-test global gate replay. All five traces agree with RTL. The [extracted table](extracted.csv) records this stage as `delay2-before-diodes`. Its 187 global-route diodes already contribute load. The subsequent repair identified another 82 antenna violations requiring 104 diodes on its first pass.

| Pre-repair corner | Setup slack (ns) | Hold slack (ns) | Setup / hold failures | Slew | Fanout | Capacitance |
|---|---:|---:|---:|---:|---:|---:|
| Slow | +0.774209 | +0.436048 | 0 / 0 | 3 | 21 | 3 |
| Typical | +5.682001 | +0.174531 | 0 / 0 | 1 | 21 | 3 |
| Fast | +8.320909 | +0.012780 | 0 / 0 | 1 | 21 | 4 |

All 21 overloaded nets would have at most eight sinks before counting the physical diode pins. These loads are included in the failure counts. The pre-repair route lacks final fill and fails electrical checks. A diagnostic copy of antenna reroute iteration 19 had one Metal2 short. Adding 47,537 filler cells to the copy and extracting again gave slow setup of +0.771808 ns and fast hold of +0.011980 ns. The 291 diodes left 30 fanout failures and one slew failure per corner. Capacitance failed on three nets at slow and typical and four at fast. This candidate was retired. The first-route and load-trial figures below describe the older build.

### Wire-length and routing study

The [guide comparison](guides.json) uses the same sized netlist for each Metal3 adjustment. Applying a 360 µm limit at global design repair added 1,886 buffers, reduced the global antenna diode count from 187 to 30 and preserved zero overflow. The final global pass adjusts only routing guides. Replaying it from the sized database reproduced the guide file, DEF and ODB byte for byte.

| Metal3 reserve after sizing | Estimated slow setup (ns) | Slow slew failures | Slow capacitance / fanout failures |
|---|---:|---:|---:|
| 16% | −0.294 | 8 | 0 / 0 |
| 14% | −2.535 | 10 | 0 / 0 |
| 12.5% | +0.441 | 0 | 0 / 0 |
| 11.5% | +0.450 | 2 | 0 / 0 |

The 12.5% guides passed all three estimated timing and electrical checks. RTL and the new zero-delay gate netlist each passed all 13 tests. The five captures matched byte for byte, including the 23,606 output records. A separate global antenna check after the new guides flagged 26 nets and 27 pins. Only checks after detailed routing, repair, fill and extraction count toward release.

## First-route ASIC results

The [first detailed route](first-route.json) reached zero router markers after pass 21. OpenROAD then found 79 antenna nets affecting 84 pins. These measurements precede the addition of 93 repair diodes. The GDS is an engineering checkpoint. It has not passed sign-off.

![KLayout rendering of the first routed Omega checkpoint with five SRAMs](first-route.png)

[Tiny Tapeout precheck](filled-precheck.json) passed all ten checks on this checkpoint after adding 50,671 filler cells. KLayout SG13CMOS5L DRC had reported 3,387 NW.b spacing markers without fillers. With fillers inserted the same deck passed. The [second metal check](filled-metal.txt) matched the same 42,467 named nets at 317,590 access points, including the added power contacts. The input hashes identify the exact GDS, LEF and powered Verilog files. Precheck does not validate timing, transistor-level LVS or the antenna fixes.

The [timed burst replays](timed-first.txt) on this checkpoint passed both the clean and corrupted cases in all three corners. Each annotated 129,787 standard-cell paths and translated 87,735 interconnect delays and 96 SRAM output delays. Each run used the middle of the delay triplets for its corner. Icarus does not check timing constraints. This limited workload can pass even when static timing fails.

At a 16.666 ns clock period, the [extracted results](extracted.csv) differ substantially from the earlier global estimates. [The slow setup path](first-route-path.rpt) starts at the E3 program counter. The extracted hold slack is positive in all three corners.

| Corner | Setup slack in ns | Hold slack in ns | Setup failures | Slew failures | Capacitance failures |
|---|---:|---:|---:|---:|---:|
| Slow | −7.405 | +0.661 | 2,732 | 293 | 66 |
| Typical | +1.512 | +0.320 | 0 | 34 | 66 |
| Fast | +6.614 | +0.127 | 0 | 5 | 67 |

Of the 624 matched nets with at least 0.05 pF estimated wire capacitance, the [median extracted-to-estimated ratio](loads.csv) was 2.127. The 90th percentile was 2.429. The wire on _23448_ measured 0.252364 pF versus a global estimate of 0.119013 pF. These values describe this placement and routing stack. They should not be applied to a new design without measuring again.

The [metal connectivity result](first-route-metal.txt) accounts for every named net through Metal4, including the SRAM connections. A deliberately shorted power-grid copy failed the same check. An earlier unfinished route also failed with 121 shared cluster detections. The first routed layout has no split or shared metal clusters at the probed ports. OpenROAD's VPWR check and transistor-level LVS remain separate issues. The strict KLayout deck stopped at an SRAM dummy delay subcircuit. The CDL lists a generic lvsres component and the layout extracts res_metal1. This prevented top-level comparison.

## Historical global layout estimates

[Synthesis](synthesis.rpt) reports 32,613 instances including five SRAMs. Standard cells use 465,935 µm² before layout. The five macros occupy 192,228 µm². After global-route repair, [cell and macro area](area.json) is 796,331 µm² or 65.9% of the core.

Every row below uses a 16.666 ns period, 0.25 ns uncertainty and the same timing derates. Each of the three corners was analyzed separately. See the [full timing table](timing.csv) and [worst setup path](critical-path.rpt). These values use **global wire estimates**.

| Checkpoint | Minimum setup in ns | Minimum hold in ns | Largest fanout violation count across corners |
|---|---:|---:|---:|
| Initial antenna repair | −0.512 | +0.115 | 27 |
| Timing repair | +0.232 | +0.130 | 27 |
| Electrical and antenna repair | −0.664 | +0.096 | 13 |
| Combined repair and fresh antenna pass | +0.722 | +0.132 | 6 |
| Incremental load and antenna repair | +0.236 | +0.129 | 0 |

Replaying the composite repair step from the initial antenna checkpoint reproduced the same DEF, netlist and SDC byte for byte and the same three timing results. The final global checkpoint has zero setup, hold, slew, fanout and capacitance violations in each corner. The [separate global antenna check](antenna.json) reports zero violating nets and pins. [Initial routing](global-route.rpt) and the [last full route before incremental repair](repair-route.rpt) have zero overflow. The final load pass inserted nine buffers on six nets. Antenna repair used 34 jumpers on 25 nets. Some earlier full re-routes emitted missing-route warnings while updating estimates. The final incremental step and fresh static timing runs used the resulting routes.

[Supply diagnostics](sram-contacts.csv) combine the placed DEF with the source SRAM GDS. All 328 Metal4 port centers connect to their respective supply groups through Metal1 to Metal4 and Via1 to Via3. The stripes overlap 167 ports directly. Each of the 15 groups has at least one contact, and the checker found no contact outside the expected supply metal. OpenROAD reports VGND connected and [49 VPWR obstruction warnings and a failed grid check](power-warnings.log). No source SRAM Metal4 drawing intersects those 49 boxes. See the [release blockers](../BUGS.md) for the remaining top-level checks.

The SRAM example settings allow PDN errors before stripe extension, disable the inline Magic and KLayout DRC and XOR steps, and disable failure on illegal overlaps. Tiny Tapeout precheck runs the SG13CMOS5L KLayout DRC separately. The local build directory contains the machine-specific netlists and board image. Only compact evidence is tracked.

## Calibrated load experiment

The [experimental placement](load-trial.json) keeps the 16.666 ns target. Applying the measured load model to the original global design changed its worst setup estimate to −9.10 ns. Three wire repair passes and timing repair took that estimate to −0.39 ns with 13 SRAM input slew failures. Thirteen dedicated drivers and another timing pass brought it to −0.018 ns. Removing 42 internal repeaters on single-load chains brought it to +0.177 ns. A fresh database read reproduced the [setup](load-trial-setup.rpt) and [hold](load-trial-hold.rpt) estimates. It found zero electrical, placement and global antenna violations. Utilization rose from 65.91% to 69.96%. This experiment was retired before extracted sign-off.

The calibrated candidate also passed 13 gate tests without delays. The five pin captures match RTL byte for byte, including 23,606 external output changes. Their hashes are recorded with the experimental placement.

## SRAM controls and boundary comparison

Strict LVS failed for the filled first route. Both unmodified IHP SRAM macros also [failed in isolation](sram-controls.json) in the same delay cell. The schematic calls its 0.26 µm by 0.60 µm resistor lvsres. KLayout extracts a res_metal1 device of the same dimensions. Both controls also report four reference-only circuits (CINVX2, CINVX8, FILLCAP4 and FILLCAP8) and skip the parent memory comparison. The controls establish that a failure occurs without any Omega wiring. Other differences may remain.

The [boundary comparison](filled-boundary.txt) using the saved LVS database matched 53 circuits including the two abstract memory masters. It matched all 45 top-level terminals and the 109 and 191 named pins of the two memory types. It also matched 42,471 nets and 71,456 instances at the top of the simplified device netlists. These counts are specific to KLayout's LVS representation. The separate metal check counts named DEF nets. Swapping address bits 0 and 1 of IMEM0 in a copy of the reference made the comparison fail. The memory internals are excluded only in this diagnostic.
