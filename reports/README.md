# Evidence for Interval Omega

The source manifest covers the design, host tooling, examples, testbenches and flow inputs. All data here is from local runs on the Omega branch. It excludes the old single-engine chip's reports.

## Functional results

| Check | Result |
|---|---|
| Icarus with IHP SRAM models | 12 of 12 passed |
| Verilator with IHP SRAM models | 12 of 12 passed |
| Icarus with the unpowered CMOS5L synthesized netlist | 12 of 12 passed |
| Icarus with the FPGA memory adapter | 12 of 12 passed |
| Icarus and Verilator lint | Both completed |
| Assembler unit checks | Four passed, including all 65,536 possible raw instruction encodings |
| Yosys SMT checks | Guard and queue each passed base, induction and cover runs at depth 7 |
| Negative controls | Four deliberate faults detected |
| Tiny Tapeout | Documentation check and user configuration generation succeeded in a path without spaces |

See [test names](simulation.csv), [trace digests](parity.csv), [formal transcript](formal.txt) and [negative controls](mutations.txt). The binary round trip permits literal words for reserved encodings. It does not prove all encodings execute correctly.

[Adaptive transfer samples](adaptive.csv) cover seven bit intervals from 64 to 6,250 clocks. [Four-engine capture](audit.csv) contains all 15,556 samples from the live fault test. [Independent replay](peer.txt) checks both streams and the pin release at cycle 7,131 relative to the capture. The SPI monitor observed the correct byte before, during and after the veto. The [interval relay](bridge.csv) records changes during the separate four-engine timing test.

The functional test clock is 20 ns for simulation convenience. The protocol tests use integer cycles. A 521-cycle UART bit corresponds to about 115,163 baud when clocked at the intended 60 MHz. None of the functional tests measures the physical maximum frequency. The external output trace starts after the first reset clock and records the cycle of each change in UO, UIO data or UIO enable. All four runs have the same 20,659 change records. The gate run has no SDF delays.

## FPGA estimate

[Yosys XC7 mapping](xc7.rpt) reports five RAMB18E1 blocks, 3,450 FDRE/FDSE flip-flops, one DSP48E1 and an estimated 6,510 logic cells. These are synthesis estimates. The FPGA test verifies the inferred memory adapter in RTL. It does not run the technology-mapped netlist or a physical board.

## Physical experiment

The [synthesis report](synthesis.rpt) contains 32,907 instances including five SRAMs. Its standard-cell area of 468,603 µm² excludes the SRAMs. [The latest global layout](area.json) occupies approximately 795,892 µm² including macros, buffers and other added cells, about 65.9% of the core.

See [all timing runs](timing.csv) for setup and hold in ns and violation counts. Each stage was measured independently at each PDK corner. The same underlying synthesis was used throughout.

| Checkpoint | Minimum setup | Minimum hold | Interpretation |
|---|---:|---:|---|
| Initial post-CTS | −0.002 | 0.100 | Placement estimate, fast hold 0.09953 before rounding |
| Second post-CTS repair | +0.313 | 0.120 | Placement estimate |
| First strict global route | −0.476 | 0.111 | Global wire estimate |
| After timing repair | −0.059 | 0.106 | Ten setup misses, 107 antenna nets flagged on recheck |
| After design and antenna repairs | −0.497 | 0.116 | Latest layout at 16.666 ns |
| Same latest layout at 17.857 ns | +0.694 | 0.116 | 56 MHz fallback estimate only |

[Global route](global-route.rpt) reports no overflow with a 12% routing reserve. [Design repair routing](repair-route.rpt) also reports no overflow before the final antenna pass. [The latest antenna recheck](antenna.json) reports zero violating nets under the global estimate. The default 30% reserve experiment had unresolved congestion. The additional resizer and strict routing parameters are in [the staged script](../tools/physical.py).

The SRAM reference flow allows initial PDN errors before stripe extension and disables some checks, including Magic DRC, the KLayout DRC and XOR steps and illegal-overlap failure. The standard flow reported 12,541 pre-extension power-grid violations. A separate check of the extended network found VGND connected and [49 VPWR warnings](power-warnings.log). The geometry diagnostic found zero intersections in the SRAM Metal4 drawing layer at those locations. See [open issues](../BUGS.md) before using any layout result.

The local ignored build directory retains the synthesis netlist, FPGA mapping, simulation outputs and selected physical checkpoints. The Git history carries the compact evidence and reproduction instructions.
