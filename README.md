# [Omega](https://github.com/ANKITRA-J/omega)

Omega is a programmable I/O processor for peripherals whose timing is learned from the wire. Four engines exchange data and timing measurements through queues. A hardware guard can block a program's illegal pin drive while other engines continue a transfer.

The [filled ASIC layout](reports/final-checks.json) met **60 MHz** at three extracted corners with ±5% timing derating. On an Arty A7-35T, the archived experiments recorded **182/182 records meeting the test scripts’ criteria at 60 MHz**, [137/137 at 36 MHz](reports/board_links/) and [1,309 valid bursts plus 27 expected rejections at 25 MHz](reports/board/). These totals include tests of deliberate faults. [Physical paths and FPGA peers](#hardware-experiments) differ by experiment. **Strict device LVS and the VPWR grid check failed. IR drop remains unverified.**

[Technical paper (20 pages)](paper/Omega.pdf) · [Claim index](paper/AUDIT.md) · [Rebuild](paper/) · [Four-minute demo script](docs/video_script.md) · [Design](#design) · [Hardware experiments](#hardware-experiments) · [ASIC timing](#asic-timing-and-layout) · [Verification](#verification) · [Limitations](#limitations-and-open-issues) · [Reproduction](#reproduction)

![Simulated UART, I²C, SPI and P7 output enable around the guard interrupt](reports/competition/concurrent.svg)

**Figure 1.** In this [RTL capture](reports/competition/concurrent.csv), the guard releases P7 at sample 2197. The SPI clock and stretched I²C transaction continue. The [paired simulation](verification/bench/concurrency.py) compares P0–P6 levels, drive values and enables cycle by cycle against a benign run. The hardware experiment below uses a separate capture counter.

## Design

The [frozen design](docs/architecture.md) at `554737d` occupies an 8 × 4 Tiny Tapeout slot on IHP SG13CMOS5L. Each engine executes 16-bit instructions from its own 256-word SRAM. A receiver can measure a bit period and queue it with a byte. A second engine can then schedule output edges without a host interrupt. The guard enforces pin ownership, open-drain restrictions and configured timing limits. A 512-word circular trace records the engine, instruction address and cause of a fault.

The frozen Verilog top remains `tt_um_ankitraj_interval` to preserve the 60 MHz checkpoint. Simple Verilog identifiers exclude the hyphen in author `ANKITRA-J`.

The [firmware](firmware/) includes four SPI modes, UART, an I²C write with clock stretching and pulse measurement. The [application matrix](reports/competition/README.md) distinguishes interactive responders, finite waveforms and replay. The [burst generator](tools/stream.py) selects lengths from 1 to 256 bytes at assembly time. Training measures the incoming period once per burst.

### Interactive protocol firmware

Three [firmware images](docs/links.md) respond to external inputs on the unchanged 60 MHz RTL. The [digital peer tests](reports/competition/links.log) check both the response and when the chip stays silent.

| Image | Observed in simulation | Remaining scope |
|---|---|---|
| CAN 2.0A data frames | 383 correct ACK slots at 125, 250 and 500 kbit/s. No ACK in 221 negative cases | Nominal bit rate, no arbitration or error confinement |
| USB low-speed interrupt IN | 91 polls exercised retry, DATA0, DATA1 and NAK. 143 invalid or unrelated requests ignored | Preconfigured address and two reports. No enumeration or HID |
| 10 Mb/s Ethernet ARP | 24 requester-specific replies with new frame checksums. 72 invalid or unmatched requests suppressed | One request per run, aligned digital input and external Manchester XOR. No PHY or IP stack |

The generic [Arty bus adapter](docs/links.md#arty-a7-35t-test-adapter) has wrapper simulation and timing results. The live experiments used separate, instrumented wrappers.

### Additional firmware experiments

[Three single-engine programs](reports/extensions/) check HDLC frames, answer two MIL-STD-1553B transmit commands and read a synthetic SWD target with parity and bounded retry. In [eight matched simulations](reports/extensions/concurrent.txt), all three ran together while E3 attempted to override a driven output. Each of the eight pad values and enables matched its control for all 8,680 samples per pair. The revised paper covers these Verilator experiments separately from the board totals.

## Hardware experiments

### 60 MHz on pi3

[Five figures from the recorded transactions](docs/figures/) include the CAN copper return, USB line states, ARP fields, UART rate sweep and interrupt counts.

The [60 MHz archive](reports/board_60mhz/) records five experiments using the same frozen core with different test wrappers. Each row counts test cases. The sixth build, `arty_bus`, has timing evidence only because JD was unconnected.

| Workload | Cases meeting criteria | What crossed the board boundary |
|---|---:|---|
| [UART to SPI](reports/board_60mhz/pi3-link-60mhz.jsonl) | 30/30 | Physical UART and JA host SPI. 26 accepted including 12 pattern and fault trials at 1 Mbaud and recovery at 115,200. Four requests from 1.275 to 2 Mbaud rejected with `0x9bbd0050`. |
| [CAN Mode 1](reports/board_60mhz/pi3-can-60mhz.jsonl) | 39/39 | At 500 kbit/s the resolved logic level left JA3 and returned via BCM9 and JB3. Sixteen 120-clock ACKs and 23 silent cases including all 15 single CRC bit flips. |
| [Concurrent veto](reports/board_60mhz/pi3-veto-60mhz.jsonl) | 18/18 | UART and JA host SPI were physical. Six clean, veto and re-armed transfer triples from 57,600 to 1 Mbaud. Every veto raised IRQ at counter 82 during both on-chip transfers, status `0x20000054`, cause 2, engine 3, maximum SCL gap 303 and no forbidden drive. |
| [USB low-speed IN](reports/board_60mhz/pi3-usb-60mhz.jsonl) | 72/72 | FPGA host peer at 1.5 Mb/s. 44 silent cases and 28 replies with retry, DATA0, DATA1 and NAK. Turnaround 141–143 clocks and zero recorded glitches. |
| [Ethernet ARP](reports/board_60mhz/pi3-arp-60mhz-10mbps.jsonl) | 23/23 | FPGA wire peer at 10 Mb/s. Six 72-byte replies with checked FCS and 17 drops. Each reply began after 641 clocks and lasted 3,456 clocks. |

The [UART script](reports/board_60mhz/scripts/pi3_link_60.py) allowed either a valid transfer or a specific rejection for five requests above 1.25 Mbaud. The CAN ACK began four clocks into the nominal slot and extended four clocks into the delimiter. The veto counter starts with I²C activity. See the [claim index](paper/AUDIT.md) for the timing conventions.

The [36 MHz runs](reports/board_links/) covered 42 CAN, 72 USB and 23 ARP cases. The ARP logs are byte-identical across clocks. The wrappers and timing reports establish the intended rates. The packet data alone cannot distinguish the runs. No differential CAN transceivers, USB PHY or PC enumeration, Ethernet PHY or RJ45 link were tested.

### FPGA timing comparison

[openXC7 estimates](docs/arty.md) used 25 MHz for link and veto and 36 MHz otherwise. [Vivado 2026.1 timing reports](reports/board_60mhz/timing/) used 60.0 MHz for every build under the Enterprise 60-day evaluation license. Frequencies in the estimate columns are timing projections. The experiments ran at the targets.

| Wrapper | openXC7 MHz | Vivado MHz | Setup slack ns | Hold slack ns |
|---|---:|---:|---:|---:|
| Bus | 47.83 | 60.08 | +0.021 | +0.036 |
| Link | 50.05 | 60.50 | +0.138 | +0.015 |
| CAN | 48.89 | 60.63 | +0.174 | +0.061 |
| Veto | 44.42 | 61.37 | +0.372 | +0.024 |
| ARP | 41.99 | 61.81 | +0.487 | +0.021 |
| USB | 41.77 | 62.21 | +0.591 | +0.024 |

All six met internal setup and hold constraints. External input and output delays are missing from the reports, so this does not establish connector timing. The [60 MHz filename list](reports/board_60mhz/bitstreams.sha256) contains no digest values. The archive covers the logs and reports. It omits the bitstreams and [five inputs required by the board scripts](docs/arty.md#hardware-replay-limits).

### Pi to Arty burst transfer at 25 MHz

The host was a Raspberry Pi on `ps1.fpgas.online` node `pi3` connected to an Arty A7-35T (XC7A35T, IDCODE `0x362d093`). The [programming record](reports/board/README.md) reports 100% SRAM loading and DONE for the standalone and link images. Their [SHA-256 values](reports/competition/bitstreams.sha256) begin with `cb033346` and `fd00d3d0`. The 100 MHz oscillator drives a PLL supplying 25 MHz. The [board guide](docs/arty.md) documents the connections and build estimates.

The host drove mode 0 SPI through JA1–4, arm and fault injection through JA7–8, and UART through A9 via `/dev/ttyUSB1`. With no `/dev/spidev*`, it generated SPI in userspace with gpiozero or lgpio. A wake byte and a training byte precede eight payload bytes. In the fault trial, the wrapper flips the sampled copy of return bit 19. A successful trial requires the corresponding CRC change. The host disarms and reloads for recovery.

| Measurement | Observed result | Evidence |
|---|---|---|
| Valid transfers | 1,309/1,309 bursts, 10,472 payload bytes, zero recorded errors or retries | [Six-log inventory](reports/board/README.md) |
| Out-of-range requests | 27/27 rejected, all with frozen status `0x9bbd0050` and E0–E3 codes 13, 11, 11, 9 | [Rate sweep](reports/board/pi3-rate-ceiling.jsonl) · [Fine sweep](reports/board/pi3-cliff-fine.jsonl) · [Extended run](reports/board/pi3-extended.jsonl) |
| Boundary payloads and endurance | 72/72 pattern trials and 1,050/1,050 endurance bursts, included in the total | [Extended run](reports/board/pi3-extended.jsonl) |
| Recovery | 115,200 baud passed after a 921,600 rejection and after trace wrap at 4,800 (`0x90`). Disarm, re-arm and final disarm probes passed. | [Runner](reports/board/scripts/pi3_extended.py) · [Probe records](reports/board/pi3-rate-ceiling.jsonl) |

The [offline audit](verification/board_audit.py) recomputes 1,306 valid CRC pairs and checks 26 full rejection records. Two paired recovery entries retain status and live verdicts for three more valid transfers and one rejection. Their CRC pairs cannot be recomputed from the saved records.

![Full requested baud sweep and expanded 500k to 550k transition region](reports/board/pi3-cliff.svg)

**Figure 2.** Each point is a distinct requested UART rate. The fastest observed pass was **520,000** (48.08 clocks/bit). The lowest observed rejection was **525,000** (47.62 clocks/bit). The [E1 configuration](tools/demo.py) sets a minimum of 24 clocks per half-bit, giving 25 MHz / 48 = **520,833.33 baud**. The highest pass is 0.16% below that bound. The measurements bracket the transition. They do not establish a continuous pass band or measure the UART clock independently.

### Concurrent operation and fault containment

The separate [omega_arty_veto wrapper](reports/board/veto_wrapper/arty_veto.v) placed an I²C target, SPI controller and P7 monitor beside the frozen RTL on the same FPGA. The Pi supplied real host and UART traffic. The [archived run](reports/board/pi3-concurrent-veto.jsonl) identifies image `ac8539bf…`. Its [openXC7 estimate](reports/board/README.md) was 44.42 MHz for the 25 MHz target.

Clean, veto and recovery passed at each of 57,600, 115,200, 230,400 and 460,800 baud. The [host program](reports/board/veto_wrapper/pi3_veto_run.py) read a 128-bit peer capture for each case.

| Observation | All 12 cases | Four veto cases |
|---|---|---|
| SPI and I²C | SPI reply `0xa5c325`, I²C address byte `0xa4` and exact payload, both ACK samples low, one STOP | IRQ asserted during both transfers |
| Stretch and pin protection | 230-clock stretch, maximum SCL gap 303 clocks, zero forbidden P7 drives observed | IRQ at count 82 of the wrapper's I²C-active counter |
| Fault state | Clean and recovery status `0x00000094` | Status `0x20000054`, frozen trace `0x2c180613`, cause 2, engine 3, PC 6 |

The board firmware adds two timing instructions before the fault. The [RTL example](reports/competition/README.md) records PC 4. The FPGA records PC 6. The FPGA peer reports transaction fields and flags. Only the paired RTL simulation compares every cycle.

## ASIC timing and layout

[OpenSTA 3.1.0](reports/board/sta_derate_check/README.md) used the filled checkpoint with extracted parasitics, a 16.666 ns clock, early/late derates of 0.95/1.05 and **0.250 ns uncertainty for both setup and hold**. The comparison run changed only hold uncertainty to 0.100 ns. The baseline reproduced [the final extraction](reports/extracted.csv) to six decimal places.

| Corner | Setup at 0.250 ns (ns) | Hold at 0.250 ns (ns) | Hold at 0.100 ns (ns) | Max-slew warnings |
|---|---:|---:|---:|---:|
| Slow, 1.08 V, 125 °C | +1.206608 | +0.420016 | +0.570016 | 0 |
| Typical, 1.20 V, 25 °C | +5.986198 | +0.172049 | +0.322049 | 0 |
| Fast, 1.32 V, −40 °C | +8.527636 | +0.016895 | +0.166895 | 0 |

The [baseline](reports/final-checks.json) has zero setup, hold, slew, capacitance and fanout violations at each corner. The smallest hold margin is **+0.016895 ns**. The **+0.167 ns** fast hold result applies only to the reduced-uncertainty comparison. The archived fast script printed both results before an unsupported trailing command failed in a separate experiment.

![Filled four-engine layout with four instruction memories and one trace memory](reports/final-layout.png)

**Figure 3.** [Filled GDS](reports/README.md#verification-of-the-filled-layout), SHA-256 `70f155b9db61f9bfaaff4f85eb8ef000f6ba2a178b6bdfa9de901a5ba5338ce2`. Detailed routing finished with zero DRC markers and zero antenna violations. The [Tiny Tapeout precheck](reports/final-precheck.xml) passed 10/10. The [metal audit](reports/final-metal.txt) found 45,078 distinct clusters for 45,078 DEF nets with zero unresolved points, split nets or shared clusters. [Boundary LVS](reports/final-boundary.txt) matched with SRAM interiors excluded.

## Verification

| Experiment | Outcome and scope |
|---|---|
| [Blind-30 at `5a13741`](reports/blind30/README.md) | **15/30 sealed** (89/123 cases). After disclosure, a public-contract checker passed **30/30** (123/123) on identical firmware and rejected **39/39** broken controls. The original windows followed reference timing, including cumulative branch delays and a misclassified Manchester command. The archive preserves both grades and the adaptive launch assumptions. These were synthetic agent-authored simulation tasks with no external jury. |
| [Functional campaigns](reports/competition/README.md) | 100,000 simulated mode 0 SPI exchanges and 10,000 paired fault trials on a separate UART-to-SPI workload. The [gate replay](reports/competition/timed.log) covers 257 SPI frames per extracted corner in one scenario. |
| [Mutation and formal checks](reports/competition/priority3/README.md) | Of 2,873 selected mutants across five modules, simulation detected 2,725 and proofs classified the other 148 as equivalent under stated assumptions. |
| [Guard and queue proofs](formal/bounds/) | Release on the deciding edge, six reachable veto causes and four per-destination queue proofs under equal traffic to the selected queue. |
| [Checker audit](reports/meta-check.txt) | Eight isolated forced-acceptance tests detected, zero escapes. Each unmodified test passed first. The [probes](verification/meta_probes.py) use small connectivity and timing fixtures. This measures sensitivity to these faults only. |

## Limitations and open issues

- **Strict device LVS failed.** Both [isolated SRAM controls](reports/sram-controls.json) reproduce a resistor-class mismatch in `RSC_IHPSG13_CDLYX1_DUMMY`. The [strict run](reports/final-lvs.json) skipped the parent SRAMs and top-level comparison. [IHP-Open-PDK issue 239](https://github.com/IHP-GmbH/IHP-Open-PDK/issues/239) concerns a related case on SG13G2. It provides no waiver for this design.
- **VPWR failed.** VGND passed. The [49 obstruction warnings](reports/power-warnings.log) had zero intersections with the source SRAM Metal4 drawing geometry. Connectivity checks do not resolve the grid failure. IR drop remains unverified.
- **Hardware scope.** No HLS video, independent JD logic-analyzer capture or commercial peripheral was available. The I²C and SPI peers and the P7 monitor used the same FPGA fabric. FPGA timing estimates rely on an incomplete clock-delay model. The ASIC results are pre-silicon analyses.
- **Protocol scope.** Training assumes a stable bit period within a burst. The host must rearm after the bounded workload. [Open engineering issues](BUGS.md) lists the model, routing and verification limits.

## Reproduction

Run these commands from the repository root with Git history through `554737d`, Python 3.11 and `shasum`. The design, competition and Blind-30 manifests use repository-relative paths. Run each of the three board manifests from its own directory.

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
python3 docs/figures/pi3.py --check
shasum -a 256 -c reports/extensions/evidence.sha256
```

To test the new links, replay the two Blind-30 checks and audit the checkers, use Icarus Verilog with vvp, Verilator 5.054 or newer, a C++20 compiler and KLayout 0.30.14 in the active Python environment. Run with assertions enabled. The simulator build writes to the ignored build directory.

```sh
python3 verification/board_links_audit.py
sh verification/bench/build.sh
python3 verification/bench/extra_links_check.py
python3 verification/bench/extra_concurrent.py
python3 verification/bench/links.py
python3 verification/bench/bus.py
python3 verification/blind30/replay_raw.py
python3 verification/blind30/spec_audit.py
python3 verification/meta_check.py
```

The [earlier clean checkout results](reports/release-check.md) separate the original measurement logs from the simulations run here. The [reproduction guide](docs/competition.md) covers the demonstration, negative controls and extended verification commands. See the [board guide](docs/arty.md), [physical build](docs/build.md), [firmware interface](docs/info.md) and [development disclosure](AI_USE.md). Large physical databases and FPGA bitstreams remain local.
