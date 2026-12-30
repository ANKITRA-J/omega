# Omega measurement notes and reproduction

[Project summary](../README.md) · [Extracted timing](#extracted-timing) · [Hosted build](#hosted-build) · [Arty](#hardware-experiments) · [Simulation](#verification) · [Commands](#reproduction)

I keep each build, frequency and test population separate. Expected rejections count as successful checks. No test used a fabricated Omega die. The [claim audit](../paper/AUDIT.md) covers the paper's evidence snapshot. More recent experiments have their own manifests.

## Extracted timing

The archived layout uses an 8 × 4 Tiny Tapeout block in IHP SG13CMOS5L. Its Verilog top is `tt_um_ankitraj_interval`. The [live viewer](https://ankitra-j.github.io/omega/) shows the separate hosted build.

[OpenSTA 3.1.0](../reports/board/sta_derate_check/README.md) evaluated the filled checkpoint with extracted parasitics, a `16.666 ns` clock, `0.95/1.05` derates, and **`0.250 ns` setup/hold uncertainty** (plus a `0.100 ns` hold-uncertainty comparison run).

| Corner | Setup @ 0.250 ns | Hold @ 0.250 ns | Hold @ 0.100 ns | Max-slew warnings |
|---|---:|---:|---:|---:|
| Slow, 1.08 V, 125 °C | +1.206608 ns | +0.420016 ns | +0.570016 ns | 0 |
| Typical, 1.20 V, 25 °C | +5.986198 ns | +0.172049 ns | +0.322049 ns | 0 |
| Fast, 1.32 V, −40 °C | +8.527636 ns | +0.016895 ns | +0.166895 ns | 0 |

All three corners had zero setup, hold, slew, capacitance and fanout violations. The [filled layout](../reports/final-checks.json) had zero routing DRC and antenna violations. It passed [10/10 prechecks](../reports/final-precheck.xml). The [metal audit](../reports/final-metal.txt) matched 45,078 nets to 45,078 clusters. The [supply check](../reports/sram-contacts.csv) traced all 328 SRAM supply ports. [Boundary LVS](../reports/final-boundary.txt) matched 57 circuits with SRAM interiors excluded.

[Archived GDS digest and sign-off inputs](../reports/final-checks.json) · [Physical build](build.md)

## Hosted build

The [CI record](ci-replay.md) at `11d9c75` shows six successful jobs across [docs](https://github.com/ANKITRA-J/omega/actions/runs/52616370304), [test](https://github.com/ANKITRA-J/omega/actions/runs/52616370339) and [GDS](https://github.com/ANKITRA-J/omega/actions/runs/52616370422). The hosted route took 4 h 09 min and had zero routing DRC errors. Precheck, gate-level tests (13/13) and viewer generation passed. The [viewer](https://ankitra-j.github.io/omega/) shows this hosted result. The [archived image](../reports/final-layout.png) comes from the separate frozen layout.

**Power.** The [hosted build](https://github.com/ANKITRA-J/omega/actions/runs/52616370422/job/163125822150) estimated **23.7 mW** at 1.20 V and 25 °C, with a worst supply drop of 0.215 mV and ground rise of 0.226 mV. CI used default supply locations and trimmed Metal4 obstructions in copies of the SRAM abstracts. These estimates are diagnostic. [VPWR and strict SRAM device LVS still fail with the original library](../BUGS.md).

## Hardware experiments

### 60 MHz on pi3

The [Arty A7-35T runs](../reports/board_60mhz/) used five wrappers around the same core. The sixth wrapper, `arty_bus`, has timing evidence only. No peripheral was connected to JD.

| Workload | Cases | Result | Outside Omega |
|---|---:|---|---|
| [Concurrent veto](../reports/board_60mhz/pi3-veto-60mhz.jsonl) | 18/18 | Clean, veto and recovery at six UART rates from 57.6 kbaud to 1 Mbaud | Pi UART and host SPI wires. I²C target, SPI controller and P7 monitor inside the FPGA. |
| [UART to SPI](../reports/board_60mhz/pi3-link-60mhz.jsonl) | 30/30 | 26 accepted, 4 rejected | Pi UART and host SPI wires. The FPGA read back its own JD pads. |
| [CAN receive and ACK](../reports/board_60mhz/pi3-can-60mhz.jsonl) | 39/39 | 16 ACKs of 120 clocks each at 500 kbit/s. 23 silent cases, including all 15 single CRC-bit flips. | Single-ended copper loop through JA3 → BCM9 → JB3. No differential transceiver. |
| [USB low-speed IN](../reports/board_60mhz/pi3-usb-60mhz.jsonl) | 72/72 | 28 replies including retries, 44 silent. Turnaround 141–143 clocks at 1.5 Mb/s. | Digital host in the FPGA. No USB PHY or PC enumeration. |
| [Ethernet ARP](../reports/board_60mhz/pi3-arp-60mhz-10mbps.jsonl) | 23/23 | Six 72-byte replies with verified FCS at 10 Mb/s, 17 drops | Digital peer and Manchester XOR in the FPGA. No PHY or RJ45. |

[CAN timing](figures/can.svg) · [USB replies](figures/usb.svg) · [ARP frames](figures/arp.svg) · [UART rate sweep](figures/uart.svg) · [Veto timeline](figures/veto.svg) · [Figure notes](figures/README.md)

- The six interrupts occurred at count 82 of the I²C-active counter. Trace `0x2c180613` identifies cause 2, engine 3 and PC 6.
- CAN ACK started four clocks (66.7 ns) into its slot. The delimiter sampled recessive.
- UART passed at a requested 1.260 Mbaud and rejected 1.275 Mbaud. All 12 pattern and fault trials at 1 Mbaud passed.

The 60 MHz fixtures shared a clock with their digital peers. CAN returned a combined signal over one physical conductor. USB had a digital host. For [10 Mb/s ARP](links.md#10-mbs-ethernet-arp), Omega computed the reply and FCS, and the [external wrapper](../reports/board_60mhz/wrappers/arty_arp_peer_60.v) XORed data P2 and phase P3 with transmit enable on P7. Neither the USB host nor the Ethernet peer in this run required an external PHY.

### FPGA timing

All [six builds](../reports/board_60mhz/timing/) met 60 MHz with zero unconstrained internal endpoints using Vivado 2026.1 Enterprise on a 60-day evaluation license. Earlier [openXC7 builds](arty.md) targeted 25 or 36 MHz. The archive contains [bitstream hashes](../reports/board_60mhz/bitstreams.sha256) and [five inputs](../reports/board_60mhz/inputs/). Binaries stay outside Git.

| Wrapper | Vivado est. (MHz) | openXC7 est. (MHz) | Setup slack (ns) | Hold slack (ns) |
|---|---:|---:|---:|---:|
| Bus | 60.08 | 47.83 | +0.021 | +0.036 |
| Link | 60.50 | 50.05 | +0.138 | +0.015 |
| CAN | 60.63 | 48.89 | +0.174 | +0.061 |
| Veto | 61.37 | 44.42 | +0.372 | +0.024 |
| ARP | 61.81 | 41.99 | +0.487 | +0.021 |
| USB | 62.21 | 41.77 | +0.591 | +0.024 |

The Vivado column estimates a ceiling from setup slack. The PLL ran at 60.0 MHz for all five live workloads. The setup and hold columns refer to that target. In the separate openXC7 builds, `nextpnr-xilinx` reports missing measured delays for the `xc7a50t` clock tree on the `xc7a35tcsg324-1` target. Those frequency estimates and ASIC extraction answer different timing questions.

### 36 MHz external devices and copper capture

The [openXC7 archive](../reports/board_phy/) records two external-device tests. Ethernet and flash routed at estimated ceilings of 39.78 and 44.04 MHz. Both operated at 36 MHz on Arty A7-35T boards. The wrappers handle pin routing, clocks and buffering. Omega generates transactions and checks protocol fields.

- **Ethernet, real external devices on pi7.** The TI DP83848J (`0x2000:0x5c90`, full duplex) connected through an RJ45 patch cable to an ASIX AX88179 (`eth-fpga`). The [log](../reports/board_phy/eth_arp_pi7_v2.jsonl) records 10/10 raw cases. Four distinct MAC/IP requests produced replies in about 0.55 ms each. Six negatives stayed silent. The [host checker](../reports/board_phy/scripts/run_eth_arp.py) compared the FPGA’s full 72-byte transmit capture with an independently computed FCS and matched the first 60 frame bytes at the NIC. The [packet capture](../reports/board_phy/eth_arp_pi7_v2.pcap) documents network traffic.
- **Linux checks.** `arping` received one reply in 1.134 ms. A kernel `ping` attempt populated `192.0.2.1 lladdr 02:00:00:00:00:01 REACHABLE`. This establishes neighbor resolution only. The image has no ICMP responder.
- **Ethernet boundary.** The FPGA configured the PHY over MDIO and buffered 72 bytes between MII and the six-clock-per-bit Omega interface. It normalized the preamble, locked on the `0x5 → 0xD` delimiter and rejected oversized background frames. The [first run](../reports/board_phy/eth_arp_pi7_v1_nibble_shift.jsonl) showed `0xfd` at byte 7 and `rx_len=76` on background traffic. The initial `pi3` link stayed down with `linux_litex` as well. The identical synthesized second design reached 35.86 MHz at seed 1 and 39.78 MHz at seed 2.
- **Flash, real external IC on pi3.** The [four read-only checks](../reports/board_phy/qspi_final.jsonl) used `STARTUPE2` CCLK, `qspi_cs` and `qspi_dq[0..1]` on the soldered Micron N25Q128_3V (128 Mb, 16 MB). Trace SRAM yielded the 20-byte RDID beginning `20 ba 18 10`, consistent with the independent loader ID. The JESD216 header began `53 46 44 50` (SFDP). RDSR was `0x00`. CS# high produced zero active edges. Eight dummy clocks before select fixed the initial `0x9f` read returning `0xff`.
- **Sealed copper capture on pi3.** The [passive listener](../reports/board_blind/) ran at 36 MHz (45.98 MHz estimated). A9 via FT2232H drove P5. BCM21 via JA8 drove P4. The four-instruction listener recorded edges. The host locked classifications before unsealing the stimulus file. The 30 family and 30 exact matches refer to the same 30 captures, including untrained UART at 19,200–460,800 baud, PWM, Manchester, pulse-width code, glitch and idle. The [scorer](../reports/board_blind/scripts/blind_score.py) checks UART rate and byte, Manchester byte, pulse-width word, and PWM duty with less than 15% period error. Glitch and idle require only a family match. The first attempt halted on unowned P0 with one entry in every trial. Only the fresh second round supplied the scored traces.

### Earlier FPGA runs

- [36 MHz](../reports/board_links/) passed 137/137 cases. ARP replies were byte-identical at 6 and 10 Mb/s with six clocks per bit.
- [25 MHz](../reports/board/README.md) delivered 1,309/1,309 valid bursts with zero retries and rejected 27/27 out-of-range requests. The [rate sweep](../reports/board/pi3-cliff.svg) passed at 520 kbaud and rejected 525 kbaud. All [12 concurrent trials](../reports/board/pi3-concurrent-veto.jsonl) passed.

## Deterministic latency and bring-up readiness

These three runs are separate from the physical Arty A7-35T board totals (`182/182`). They exercise the frozen core (`554737d`) and filled checkpoint (`70f155b9…`) in simulation and gate-level timing.

| Experiment | Scope | Result |
|---|---|---|
| [Feed-to-order benchmark](../reports/feed_bench/) | 60 MHz Verilator RTL sim | Four concurrent engines parsed **5,120** synthetic 7-byte quotes (CRC-16/CCITT-FALSE, price collar, size check) and returned **1,024/1,024** replies with **0** false, dropped or wrong orders. Every reply started **305 clocks (5,083.333 ns)** after the last input strobe (`min = p50 = p99 = p99.9 = max`, **0 jitter**). Across **13,763,200** compared cycles, a mid-burst P3 hijack fault changed only the interrupt output (`drive/enable differences = 0`, `latency delta = 0`). Independent peer rejected **4/4** negative controls. |
| [Tiny Tapeout bring-up self-test](../reports/tt_bringup/) | Standalone [MicroPython host](../bringup/tt_host.py) on simulated pins | Exercised the frozen core through the public 48-bit SPI port (**28,946,520** clocks, zero internal register peeks). Checks covered signature `0x4f4d`, bad CRC-32 loader rejection, all **4** SRAM banks (`255` IMM readbacks + `HALT`), all **4** queues (`full`, simultaneous pop, credit retry, FIFO `5/5`), circular trace wrap (`511` retained transitions), CRC-16 (`0x29b1`), all **6** guard veto causes and abort/recovery. Also replayed verbatim inside the real [MicroPython 1.29.0 Unix VM](../reports/tt_bringup_mpy/) via `ffi` (all 16 `PASS` lines byte-identical). No fabricated die or physical RP2040 was tested. |
| [Host SPI external delay budget](../reports/tt_mux_timing/) | Mode 0 gate-level SDF (`70f155b9…`, 41 points/corner) | Last passing modeled round-trip delays (`ui_in` + `uo_out`) were **7.682 ns** slow, **9.410 ns** typical and **10.464 ns** fast (first failures at 7.683, 9.411 and 10.465 ns). This covers host SPI only. Shuttle mux delays remain unmeasured. [Delay sweep plot](../reports/tt_mux_timing/mux_budget.svg) |

[Latency histogram](../reports/feed_bench/latency.svg) · [Hardware setup and scope](arty.md)

## Verification

[Protocol catalog](../reports/competition/README.md#what-the-25-examples-actually-do) · [Reproduction guide](competition.md) · [Formal proofs](../formal/bounds/) · [CI replay](ci-replay.md) · [Agent-assisted development](../AI_USE.md)

| Suite | Outcome and scope |
|---|---|
| [Blind-30](../reports/blind30/README.md) | 89/123 cases in the sealed evaluation and 123/123 after disclosure. The second checker rejected 39/39 broken controls. An agent generated the synthetic tasks. |
| [Functional campaigns](../reports/competition/README.md) | 100,000 simulated mode 0 SPI exchanges, 10,000 paired fault trials covering guard causes 1–5, and [gate-level replay](../reports/competition/timed.log) of 257 SPI frames per extracted corner. |
| [Mutation & formal](../reports/competition/priority3/README.md) | Across five modules, tests killed 2,725 variants and proofs established equivalence for the other 148. |
| [Guard & queue proofs](../formal/bounds/) | Release on the deciding edge, six reachable veto causes, and four per-destination queue proofs under equal destination traffic. |
| [Checker audit](../reports/meta-check.txt) | 8/8 forced-acceptance probes detected. Zero escapes on the small connectivity and timing fixtures. |

### Concurrent transfers and faults in RTL simulation

[![P7 releases at the interrupt while SPI and I²C continue](../reports/competition/concurrent.svg)](../reports/competition/README.md#a-fault-during-two-simultaneous-buses)

In the [paired simulation](../verification/bench/concurrency.py), P7 released at cycle 2,197. The other seven pins matched the control on every cycle. The FPGA test above used a different counter.

- In the separate [six-cause campaign](../reports/veto6/), I recorded 1,000 pairs per cause. Healthy outputs matched on all 72,764,339 compared clocks across 24,000 paired transfers. Trigger to IRQ took 4–31 clocks including synchronization and firmware delays. On a matched policy row, P2 could drive low for one clock before release.
- The [concurrency matrix](../reports/concurrency/) contains 32 solo baselines, 416 exact comparisons and 32 deliberately contended cases. The same E0 output loop held its schedule with both codecs active, background queue traffic and host readback. Putting a blocking write on E0's timing path made it sensitive to other writers to the same destination. A low interval grew by as many as eight clocks. While recording, TRACE returns `0xffffffff`. The successful reads used a frozen recorder.
- The [one-page tutorial](tutorial.md) shows why the trace sees a released pull-up two clocks later than the drive checker. It includes normal transmission and a deliberately illegal high drive.

### Extra protocols in RTL simulation

| Experiment | Evidence | Result |
|---|---|---|
| [Extra protocols](../reports/extensions/) | RTL with independent digital peers | 104 HDLC, 93 MIL-STD-1553B and 72 SWD sessions. Eight paired trials combined three protocols and a veto. |

These [simulations](../reports/competition/links.log) ran separately from the board trials.

| Interactive RTL firmware (frozen 60 MHz) | Observed in simulation | Remaining scope |
|---|---|---|
| CAN 2.0A data frames | 383 ACKs at 125, 250 and 500 kbit/s, 221 silent | Nominal bit rate without arbitration or error confinement |
| USB low-speed interrupt IN | 91 replies including retries, DATA0/1 and NAK, 143 ignored | Preconfigured address and two reports |
| 10 Mb/s Ethernet ARP | 24 replies with new FCS, 72 dropped | One request per run with external Manchester XOR |

### Firmware sizes

At 60 MHz the [ARP firmware](../tools/arp10.py) occupies 194 + 148 + 158 + 211 = 711 instructions (1,422 bytes). The largest of the 13 [USB simulation images](../verification/bench/links.py) uses 209 + 203 + 122 + 80 = 614 instructions (1,228 bytes). That image uses address 63, endpoint 7 and two eight-byte zero reports. The four 60 MHz FPGA USB images are a separate selection. Each engine has a 256-word limit. These totals exclude host frames and configuration.

For the [UART-to-SPI example](../README.md#assemble-a-program), the assembler prints 21 words for E1. The bridge generator emits 61 host frames of 48 bits. [More programs](competition.md#generate-the-programs)

## Limitations and open issues

- **Power integrity.** VGND passed with the original SRAM abstracts. On VPWR, Magic’s 134 overlaps merge into exactly the 49 regions flagged by OpenROAD (842.6628 µm²). No SRAM Metal4 drawing crosses them. The [frozen-layout experiment](ci-replay.md#supply-geometry-and-diagnostic-ir-drop) used edited abstracts and estimated 0.244 mV supply drop and 0.236 mV ground rise. Neither this run nor CI establishes power integrity on the original abstracts.
- **Strict device LVS failed** on the [full layout](../reports/final-lvs.json) and both [isolated SRAM macros](../reports/sram-controls.json). After mapping resistor classes, the array widths still differ between layout (0.20 µm) and CDL (0.26 µm). See the [device comparison](ci-replay.md#device-comparison), [IHP issue 239](https://github.com/IHP-GmbH/IHP-Open-PDK/issues/239) and [PR 1121](https://github.com/IHP-GmbH/IHP-Open-PDK/pull/1121). The supplied fast SRAM library uses −55 °C while logic and I/O use −40 °C.
- **Board timing.** External connector and LED delays and the actual FT2232H wire rate were not independently measured. The openXC7 estimates use an incomplete clock-delay model.
- **Protocol coverage.** CAN assumes nominal timing and has no differential transceiver. USB uses a preconfigured endpoint without a USB PHY or PC enumeration. ARP handles one request per load. The external 10BASE-T run used an FPGA bridge to the PHY. No IP, ICMP or TCP stack was exercised. See the [protocol guide](links.md) and [open issues](../BUGS.md).

## Reproduction

The paper inventory and the 14 design and experiment manifests below contain overlapping file references. I keep the board commands relative to their archive directories.

Run the offline audit from the repository root with Python 3.9 or later. The [PDF check](../paper/README.md) requires Python 3.11+, ReportLab 4.4.10 and pypdf.

```sh
git diff --exit-code 554737d -- src spec reports/final-checks.json
shasum -a 256 -c paper/sources.sha256
python3 paper/audit.py
make -C paper check
```

### Design and experiment manifests

```sh
shasum -a 256 -c reports/design.sha256
shasum -a 256 -c reports/competition/evidence.sha256
shasum -a 256 -c reports/blind30/evidence.sha256
shasum -a 256 -c reports/extensions/evidence.sha256
shasum -a 256 -c reports/feed_bench/evidence.sha256
shasum -a 256 -c reports/tt_bringup/evidence.sha256
shasum -a 256 -c reports/tt_mux_timing/evidence.sha256
(cd reports/board && shasum -a 256 -c evidence.sha256)
(cd reports/board_links && shasum -a 256 -c evidence.sha256)
(cd reports/board_60mhz && shasum -a 256 -c evidence.sha256)
(cd reports/board_phy && shasum -a 256 -c evidence.sha256)
(cd reports/board_blind && shasum -a 256 -c evidence.sha256)
shasum -a 256 -c reports/veto6/evidence.sha256
shasum -a 256 -c reports/concurrency/evidence.sha256
```

### Offline checks

The [paper audit](../paper/audit.py) checks its own evidence snapshot. Recount the later experiments separately.

```sh
python3 verification/bench/audit_results.py
python3 verification/priority3/results.py
python3 verification/board_audit.py
python3 docs/figures/pi3.py --check
python3 reports/board_blind/scripts/blind_score.py reports/board_blind
python3 reports/veto6/check.py
python3 reports/concurrency/check.py
```

### Simulation commands

See the [six-cause replay](../reports/veto6/README.md#reproduction), [concurrency replay](../reports/concurrency/README.md#reproduction) and [tutorial](tutorial.md). For the earlier campaigns, use a disposable checkout. Some runs need the original extracted netlist, cell models and SDF files outside Git. Keep archived results intact.

Simulation replay requires Icarus Verilog, Verilator 5.054+, a C++20 compiler and KLayout 0.30.14.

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
python3 reports/feed_bench/run.py
python3 bringup/check.py
python3 reports/tt_mux_timing/run.py
```

[Demo script](video_script.md) · [Burst generator](../tools/stream.py) · [Release checks](../reports/release-check.md) · [Board guide](arty.md) · [Pinout](info.md) · [Credits](../NOTICE)
