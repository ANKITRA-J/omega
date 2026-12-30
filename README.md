# Omega

**Omega is a four-engine programmable I/O processor for Tiny Tapeout.** A UART sensor can change speed between bursts, but an SPI peripheral needs a clock for every bit. Omega measures the UART bit time from a training byte and uses it to generate the SPI clock. Once the host loads the firmware, the engines handle the transfer on their own.

[ISA guide](docs/architecture.md#execution) · [Assembler](#assemble-a-program) · [Examples](firmware/) · [Verification write-up](reports/competition/README.md) · [Results](#main-results) · [Paper](paper/Omega.pdf) · [AI use](AI_USE.md)

## What can change in firmware?

After [freezing the RTL at `554737d`](https://github.com/ANKITRA-J/omega/commit/554737d), I added [CAN receive and ACK, USB low-speed interrupt IN and Ethernet ARP replies](docs/links.md) **without changing the core**. I also tested [HDLC, a MIL-STD-1553B remote terminal and SWD reads](reports/extensions/) in simulation.

[Blind-30](reports/blind30/README.md) tested 30 new synthetic protocols in RTL simulation. The sealed programs scored **15/30**. Some of the grader’s timing windows drifted with its reference programs. After disclosure, a checker based on the public specifications scored the **same programs 30/30** and rejected 39/39 broken controls.

## Design

```mermaid
flowchart LR
    subgraph Omega
        E["4 engines<br/>256 words each"] <--> Q["4 queues<br/>Bytes and intervals"]
        E -->|Pin requests| G["Hardware guard"]
        G -->|Fault| T["512-word trace"]
    end
    H["External host"] -->|SPI load| E
    I["Pin samples"] --> E
    G --> P["Output pins"]
```

Each engine runs 16-bit instructions from private SRAM. The on-chip queues carry measured intervals alongside data, so one engine can use another’s timing. Two shared codecs handle CRC updates and bit stuffing.

**The hardware guard** checks pin ownership, drive mode and timing. In [six Arty A7 fault trials](reports/board_60mhz/pi3-veto-60mhz.jsonl), engine 3 tried to drive open-drain pin P7 high. The guard released P7 and raised an interrupt. The trace recorded the cause, engine and program counter. Concurrent I²C and SPI transfers finished correctly in all six trials.

### Assemble a program

In the UART-to-SPI bridge, [engine 0](firmware/autobaud.asm) measures a training byte (`0x55`) and queues the next byte with its bit time. [Engine 1](firmware/auto_spi.asm) sets its timing with three instructions.

```text
get
adapt 1
reject
```

`get` reads the byte and interval. `adapt 1` halves the interval for the SPI half-period. `reject` stops the engine if the timing exceeds its limits.

Run both commands from the repository root. The [assembler](tools/omega.py) lists 21 instructions for engine 1. The bridge generator prints 61 host SPI frames of 48 bits each.

```sh
python3 tools/omega.py firmware/auto_spi.asm
python3 tools/demo.py bridge
```

[Opcode definitions](spec/interval.yaml) · [SPI loading and pin setup](docs/info.md#how-to-test) · [Host commands](docs/architecture.md#host) · [More programs](docs/competition.md#generate-the-programs)

## Main results

| Test | Result |
|---|---|
| [Arty A7-35T at 60 MHz](#60-mhz-on-pi3) | **182/182** cases met their expected outcome across five workloads, including deliberate rejections. |
| [Physical Ethernet PHY, Flash & Blind Test (`36 MHz`)](#physical-ethernet-phy-and-spi-flash-36-mhz-openxc7) | **10/10** real RJ45/Cat5e **10BASE-T ARP** + `arping` (`1.134 ms`) + Linux **`ip neigh REACHABLE`**; **4/4** **Micron `N25Q128_3V`** flash (`"SFDP"`); **30/30** sealed blind hardware signals on copper (`pi3`). |
| [Frozen ASIC layout](#asic-timing-and-layout) | **60 MHz** extracted timing at three corners. Minimum hold slack **+16.9 ps**. Tiny Tapeout precheck **10/10**. |
| [Verification](#verification) | **2,873** mutations tested. 2,725 detected, 148 proved equivalent, zero unexplained. |
| [Hosted CI at `11d9c75`](docs/ci-replay.md) | **6/6 jobs passed** across [docs](https://github.com/ANKITRA-J/omega/actions/runs/52616370304), [test](https://github.com/ANKITRA-J/omega/actions/runs/52616370339) and [GDS](https://github.com/ANKITRA-J/omega/actions/runs/52616370422), including precheck, 13/13 gate tests and the viewer. |
| [Feed-to-order & bring-up](#deterministic-latency-and-bring-up-readiness) | **305 clocks (5.083 µs), 0 jitter** across 1,024 replies (RTL sim); RP2040 bring-up script passed all 6 veto causes; SPI delay budget **7.682 ns** slow (SDF). |

**Power.** The [hosted build](https://github.com/ANKITRA-J/omega/actions/runs/52616370422/job/163125822150) estimated **23.7 mW** at 1.20 V and 25 °C, with a worst supply drop of 0.215 mV and ground rise of 0.226 mV. CI used default supply locations and trimmed Metal4 obstructions in copies of the SRAM abstracts. These estimates are diagnostic. [VPWR and strict SRAM device LVS still fail with the original library](BUGS.md).

[Showcase](https://omega-asic.pages.dev/) · [Live GDS viewer](https://ankitra-j.github.io/omega/) · [Claim audit](paper/AUDIT.md) · [Open issues](BUGS.md) · [Apache-2.0](LICENSE)

## Deterministic latency and bring-up readiness

These three runs are separate from the physical Arty A7-35T board totals (`182/182`). They exercise the frozen core (`554737d`) and filled checkpoint (`70f155b9…`) in simulation and gate-level timing.

[![Response latency histogram at 60 MHz in RTL simulation: all 1,024 replies at 305 clocks with 0 jitter](reports/feed_bench/latency.svg)](reports/feed_bench/latency.svg)

| Experiment | Scope | Result |
|---|---|---|
| [Feed-to-order benchmark](reports/feed_bench/) | 60 MHz Verilator RTL sim | Four concurrent engines parsed **5,120** synthetic 7-byte quotes (CRC-16/CCITT-FALSE, price collar, size check) and returned **1,024/1,024** replies with **0** false, dropped or wrong orders. Every reply started **305 clocks (5,083.333 ns)** after the last input strobe (`min = p50 = p99 = p99.9 = max`, **0 jitter**). Across **13,763,200** compared cycles, a mid-burst P3 hijack fault changed only the interrupt output (`drive/enable differences = 0`, `latency delta = 0`). Independent peer rejected **4/4** negative controls. |
| [Tiny Tapeout bring-up self-test](reports/tt_bringup/) | Standalone [MicroPython host](bringup/tt_host.py) on simulated pins | Exercised the frozen core strictly through the public 48-bit SPI port (**28,946,520** clocks, zero internal register peeks): signature `0x4f4d`, bad CRC-32 loader rejection, all **4** SRAM banks (`255` IMM readbacks + `HALT`), all **4** queues (`full`, simultaneous pop, credit retry, FIFO `5/5`), circular trace wrap (`511` retained transitions), CRC-16 (`0x29b1`), all **6** guard veto causes and abort/recovery. No fabricated die or physical RP2040 was tested. |
| [Host SPI external delay budget](reports/tt_mux_timing/) | Mode 0 gate-level SDF (`70f155b9…`, 41 points/corner) | Last passing modeled round-trip delays (`ui_in` + `uo_out`) were **7.682 ns** slow, **9.410 ns** typical and **10.464 ns** fast (first failures at 7.683, 9.411 and 10.465 ns). Covers host SPI only; shuttle mux delays remain unmeasured. [Delay sweep plot](reports/tt_mux_timing/mux_budget.svg) |

## Hardware experiments

### On-chip and external functions

Omega runs the firmware and controls the pins. The Raspberry Pi loads each test and reads the results. Some peers share the Arty FPGA but sit **outside the Omega core**.

For [10 Mb/s Ethernet ARP](docs/links.md#10-mbs-ethernet-arp), Omega checks the request, builds the reply and computes its frame check sequence. It outputs data on P2, phase on P3 and transmit enable on P7. **The Manchester XOR is external to Omega.** In the `60 MHz` `pi3` run below, the [FPGA wrapper](reports/board_60mhz/wrappers/arty_arp_peer_60.v) combined `P2 XOR P3` for an on-FPGA digital peer. A separate [`36 MHz` `openXC7` run](reports/board_phy/) bridged Omega through a dumb IEEE 802.3 Clause 22 MII↔Manchester buffer onto the Arty A7's real **TI DP83848J** PHY and Cat5e/6 cable.

### Physical Ethernet PHY and SPI Flash (`36 MHz`, `openXC7`)

Separate from the `60 MHz` Vivado `pi3` totals (`182/182`), [`reports/board_phy/`](reports/board_phy/) exercised the unmodified frozen core (`554737d`) against **real external silicon ICs and a real Linux NIC over copper**:

| Physical target | Node | Path | Result |
|---|---|---|---|
| [10BASE-T Ethernet ARP](reports/board_phy/eth_arp_pi7_v2.jsonl) | `pi7` | Arty RJ45 ↔ **TI DP83848J** (`0x2000:0x5c90`, 10BASE-T FD) ↔ Cat5e/6 ↔ **ASIX AX88179** (`eth-fpga`, `10 Mb/s`) | **10/10** raw frames (`4` distinct MAC/IP replies with verified FCS, `~0.55 ms` RTT, `6` silent negatives), **`arping` 1/1 (`1.134 ms`)**, Linux kernel `ping` → **`192.0.2.1 lladdr 02:00:00:00:00:01 REACHABLE`**. [`eth_arp_pi7_v2.pcap`](reports/board_phy/eth_arp_pi7_v2.pcap) |
| [16 MB SPI Flash IC](reports/board_phy/qspi_final.jsonl) | `pi3` | Soldered **Micron `N25Q128_3V`** (128 Mb) via `STARTUPE2` `CCLK` and `qspi_cs`/`qspi_dq[0..1]` (read-only passthrough) | **4/4** decoded directly from Omega's on-chip trace SRAM: 20-byte `RDID` **`0x20ba1810...`** (matches `openFPGALoader`), JESD216 **`"SFDP"`** (`53 46 44 50`), `RDSR` `0x00`, `CS#`-high control (`0` active edges). |
| [Sealed blind wire test](reports/board_blind/) | `pi3` | `A9` (`FT2232H` UART) → `P5` and `BCM 21` (`JA8`) → `P4`, pure passthrough into trace SRAM (`45.98 MHz`) | **30/30 family, 30/30 exact** across randomized UART (`19200`–`460800` baud, no `0x55`), PWM, Manchester, PW-code, glitch and idle trials (`truth.json` SHA-256 sealed before capture; classifier ran offline before unsealing). |

Both wrappers contain zero protocol, MAC, IP, SPI, or CRC logic. These two builds ran at **`36.0 MHz`** (achieving `39.78` and `44.04 MHz`) because they were placed and routed locally with open-source `openXC7` — `nextpnr-xilinx` lacks measured `xc7a50t` clock-tree delays and routes these wrappers around 40–48 MHz on `xc7a35tcsg324-1`. On the exact same Artix-7 chip, Vivado 2026.1 closed all six earlier wrappers above **60.0 MHz** (`60.08–62.21 MHz`), and the frozen IHP ASIC closes **60.0 MHz** across all three extracted corners with zero max-slew warnings. The Ethernet run is one-request-per-load via a dumb 72-byte MII↔Manchester CDC buffer (with standard `0x5 → 0xD` SFD locking after the first live run captured an odd-nibble DP83848J preamble drop, retained in [`eth_arp_pi7_v1_nibble_shift.jsonl`](reports/board_phy/eth_arp_pi7_v1_nibble_shift.jsonl), and a `72`-byte length gate skipping background DHCP/mDNS frames). The QSPI test uses 8 dummy clocks with `CS#` high before asserting `CS#` (Xilinx UG470 `STARTUPE2` startup gate).

<details>
<summary>Bugs and hardware quirks caught during simulation and live bring-up</summary>

- **Simulation & synthesis (before flashing):** Icarus caught a 6-bit MDIO counter truncation (`6'd64` wrapping to `0`, widened to `7'd64`), Yosys rejected a mixed async/sync reset on `mdio_oe`, `nextpnr-xilinx` missed `36.00 MHz` by `0.11 ns` at seed 1 (`35.86 MHz` → `39.78 MHz` at seed 2), and synthetic checks on the offline blind classifier tightened its UART baud tie-break against sub-multiple rates.
- **Physical `pi3` → `pi7` Ethernet:** `pi3`'s `eth1` stayed `Link detected: no` even under `pi3`'s built-in `linux_litex` bitstream, isolating a link issue before moving to `pi7`'s `eth-fpga`. On `pi7`, the first live run ([`eth_arp_pi7_v1_nibble_shift.jsonl`](reports/board_phy/eth_arp_pi7_v1_nibble_shift.jsonl)) exposed an odd-nibble DP83848J preamble drop (`0xfd` at byte 7) and OS DHCP/mDNS traffic (`rx_len=76`). Adding IEEE 802.3 Clause 22 `0x5 → 0xD` SFD locking and the 72-byte frame gate yielded `10/10`, `arping`, and kernel `REACHABLE`.
- **Micron `N25Q128_3V` flash (`pi3`):** The initial `0x9F` read returned `0xff` because Xilinx `STARTUPE2` suppresses the first `CCLK` edges after configuration (UG470). Adding 8 dummy clocks with `CS#` high recovered `20 ba 18 10...` and JESD216 `"SFDP"`.
- **Sealed blind test Round 1 (`pi3`):** The first listener included `pin 0 z` with empty ownership rules (`cfg=[]`), so Omega's own hardware pin guard vetoed and halted engine 0 on cycle 1 (`entries=1` on all 30 trials) before any wire stimulus arrived. Removing `pin 0 z` produced the passive 4-instruction listener and the fresh sealed `30/30` Round 2 in [`reports/board_blind/`](reports/board_blind/).

</details>

### 60 MHz on pi3

The [Arty A7-35T runs](reports/board_60mhz/) used five wrappers around the same core. The sixth wrapper, `arty_bus`, has timing evidence only. No peripheral was connected to JD.

| Workload | Cases | Result | Outside Omega |
|---|---:|---|---|
| [Concurrent veto](reports/board_60mhz/pi3-veto-60mhz.jsonl) | 18/18 | Clean, veto and recovery at six UART rates from 57.6 kbaud to 1 Mbaud | Pi UART and host SPI wires. I²C target, SPI controller and P7 monitor inside the FPGA. |
| [UART to SPI](reports/board_60mhz/pi3-link-60mhz.jsonl) | 30/30 | 26 accepted, 4 rejected | Pi UART and host SPI wires. The FPGA read back its own JD pads. |
| [CAN receive and ACK](reports/board_60mhz/pi3-can-60mhz.jsonl) | 39/39 | 16 ACKs of 120 clocks each at 500 kbit/s. 23 silent cases, including all 15 single CRC-bit flips. | Single-ended copper loop through JA3 → BCM9 → JB3. No differential transceiver. |
| [USB low-speed IN](reports/board_60mhz/pi3-usb-60mhz.jsonl) | 72/72 | 28 replies including retries, 44 silent. Turnaround 141–143 clocks at 1.5 Mb/s. | Digital host in the FPGA. No USB PHY or PC enumeration. |
| [Ethernet ARP](reports/board_60mhz/pi3-arp-60mhz-10mbps.jsonl) | 23/23 | Six 72-byte replies with verified FCS at 10 Mb/s, 17 drops | Digital peer and Manchester XOR in the FPGA. No PHY or RJ45. |

[CAN timing](docs/figures/can.svg) · [USB replies](docs/figures/usb.svg) · [ARP frames](docs/figures/arp.svg) · [UART rate sweep](docs/figures/uart.svg) · [Veto timeline](docs/figures/veto.svg) · [Figure notes](docs/figures/README.md)

<details>
<summary>Timing details and earlier board runs</summary>

- The six interrupts occurred at count 82 of the I²C-active counter. Trace `0x2c180613` identifies cause 2, engine 3 and PC 6.
- CAN ACK started four clocks (66.7 ns) into its slot. The delimiter sampled recessive.
- UART passed at a requested 1.260 Mbaud and rejected 1.275 Mbaud. All 12 pattern and fault trials at 1 Mbaud passed.
- [36 MHz](reports/board_links/) passed 137/137 cases. ARP replies were byte-identical at 6 and 10 Mb/s with six clocks per bit.
- [25 MHz](reports/board/README.md) delivered 1,309/1,309 valid bursts with zero retries and rejected 27/27 out-of-range requests. The [rate sweep](reports/board/pi3-cliff.svg) passed at 520 kbaud and rejected 525 kbaud. All [12 concurrent trials](reports/board/pi3-concurrent-veto.jsonl) passed.

</details>

<details>
<summary>FPGA timing comparison across all six wrappers</summary>

All [six builds](reports/board_60mhz/timing/) met 60 MHz with zero unconstrained internal endpoints using Vivado 2026.1 Enterprise on a 60-day evaluation license. Earlier [openXC7 builds](docs/arty.md) targeted 25 or 36 MHz. The archive contains [bitstream hashes](reports/board_60mhz/bitstreams.sha256) and [five inputs](reports/board_60mhz/inputs/). Binaries stay outside Git.

| Wrapper | openXC7 est. (MHz) | Vivado est. (MHz) | Setup slack (ns) | Hold slack (ns) |
|---|---:|---:|---:|---:|
| Bus | 47.83 | 60.08 | +0.021 | +0.036 |
| Link | 50.05 | 60.50 | +0.138 | +0.015 |
| CAN | 48.89 | 60.63 | +0.174 | +0.061 |
| Veto | 44.42 | 61.37 | +0.372 | +0.024 |
| ARP | 41.99 | 61.81 | +0.487 | +0.021 |
| USB | 41.77 | 62.21 | +0.591 | +0.024 |

</details>

## ASIC timing and layout

The archived layout uses an 8 × 4 Tiny Tapeout block in IHP SG13CMOS5L. Its Verilog top is `tt_um_ankitraj_interval`. The [live viewer](https://ankitra-j.github.io/omega/) shows the separate hosted build.

[OpenSTA 3.1.0](reports/board/sta_derate_check/README.md) evaluated the filled checkpoint with extracted parasitics, a `16.666 ns` clock, `0.95/1.05` derates, and **`0.250 ns` setup/hold uncertainty** (plus a `0.100 ns` hold-uncertainty comparison run).

| Corner | Setup @ 0.250 ns | Hold @ 0.250 ns | Hold @ 0.100 ns | Max-slew warnings |
|---|---:|---:|---:|---:|
| Slow, 1.08 V, 125 °C | +1.206608 ns | +0.420016 ns | +0.570016 ns | 0 |
| Typical, 1.20 V, 25 °C | +5.986198 ns | +0.172049 ns | +0.322049 ns | 0 |
| Fast, 1.32 V, −40 °C | +8.527636 ns | +0.016895 ns | +0.166895 ns | 0 |

All three corners had zero setup, hold, slew, capacitance and fanout violations. The [filled layout](reports/final-checks.json) had zero routing DRC and antenna violations. It passed [10/10 prechecks](reports/final-precheck.xml). The [metal audit](reports/final-metal.txt) matched 45,078 nets to 45,078 clusters. The [supply check](reports/sram-contacts.csv) traced all 328 SRAM supply ports. [Boundary LVS](reports/final-boundary.txt) matched 57 circuits with SRAM interiors excluded.

| [Frozen layout](reports/final-layout.png) | [Concurrent veto in RTL simulation](reports/competition/README.md#a-fault-during-two-simultaneous-buses) |
|---|---|
| [![Four instruction memories and a trace memory](reports/final-layout.png)](reports/final-layout.png) | [![P7 releases at the interrupt while SPI and I²C continue](reports/competition/concurrent.svg)](reports/competition/concurrent.svg) |

In the [paired simulation](verification/bench/concurrency.py), P7 released at cycle 2,197. The other seven pins matched the control on every cycle. The FPGA test above used a different counter.

[Archived GDS digest and sign-off inputs](reports/final-checks.json) · [Physical build](docs/build.md)

## Verification

[Protocol catalog](reports/competition/README.md#what-the-25-examples-actually-do) · [Reproduction guide](docs/competition.md) · [Formal proofs](formal/bounds/) · [CI replay](docs/ci-replay.md) · [Agent-assisted development](AI_USE.md)

| Suite | Outcome and scope |
|---|---|
| [Blind-30](reports/blind30/README.md) | 89/123 cases in the sealed evaluation and 123/123 after disclosure. The second checker rejected 39/39 broken controls. Agents authored the synthetic tasks. |
| [Functional campaigns](reports/competition/README.md) | 100,000 simulated mode 0 SPI exchanges, 10,000 paired fault trials, and [gate-level replay](reports/competition/timed.log) of 257 SPI frames per extracted corner. |
| [Mutation & formal](reports/competition/priority3/README.md) | Across five modules, tests killed 2,725 variants and proofs established equivalence for the other 148. |
| [Guard & queue proofs](formal/bounds/) | Release on the deciding edge, six reachable veto causes, and four per-destination queue proofs under equal destination traffic. |
| [Checker audit](reports/meta-check.txt) | 8/8 forced-acceptance probes detected, zero escapes on small connectivity/timing fixtures. |

## Extra protocol tests (separate from board totals)

| Experiment | Evidence | Result |
|---|---|---|
| [Extra protocols](reports/extensions/) | RTL with independent digital peers | 104 HDLC, 93 MIL-STD-1553B and 72 SWD sessions. Eight paired trials combined three protocols and a veto. |

<details>
<summary>CAN, USB and Ethernet in RTL simulation</summary>

These [simulations](reports/competition/links.log) ran separately from the board trials.

| Interactive RTL firmware (frozen 60 MHz) | Observed in simulation | Remaining scope |
|---|---|---|
| CAN 2.0A data frames | 383 ACKs at 125, 250 and 500 kbit/s, 221 silent | Nominal bit rate without arbitration or error confinement |
| USB low-speed interrupt IN | 91 replies including retries, DATA0/1 and NAK, 143 ignored | Preconfigured address and two reports |
| 10 Mb/s Ethernet ARP | 24 replies with new FCS, 72 dropped | One request per run with external Manchester XOR |

</details>

## Limitations and open issues

- **Power integrity.** VGND passed with the original SRAM abstracts. On VPWR, Magic’s 134 overlaps merge into exactly the 49 regions flagged by OpenROAD (842.6628 µm²). No SRAM Metal4 drawing crosses them. The [frozen-layout experiment](docs/ci-replay.md#supply-geometry-and-diagnostic-ir-drop) used edited abstracts and estimated 0.244 mV supply drop and 0.236 mV ground rise. Neither this run nor CI establishes power integrity on the original abstracts.
- **Strict device LVS failed** on the [full layout](reports/final-lvs.json) and both [isolated SRAM macros](reports/sram-controls.json). After mapping resistor classes, the array widths still differ between layout (0.20 µm) and CDL (0.26 µm). See the [device comparison](docs/ci-replay.md#device-comparison), [IHP issue 239](https://github.com/IHP-GmbH/IHP-Open-PDK/issues/239) and [PR 1121](https://github.com/IHP-GmbH/IHP-Open-PDK/pull/1121). The supplied fast SRAM library uses −55 °C while logic and I/O use −40 °C.
- **Board timing.** External connector and LED delays and the actual FT2232H wire rate were not independently measured. The openXC7 estimates use an incomplete clock-delay model.
- **Protocol coverage.** CAN assumes nominal timing (no differential transceiver). USB uses a preconfigured endpoint (no USB PHY or PC enumeration). ARP handles one request per load (real 10BASE-T PHY/RJ45 tested at `36 MHz` in [`reports/board_phy/`](reports/board_phy/) via a dumb MII↔Manchester buffer; no IP/ICMP/TCP). The [protocol guide](docs/links.md) details the digital interfaces, and [BUGS.md](BUGS.md) lists remaining timing, recovery and coverage limits.

## Reproduction

Run the offline audit from the repository root with Python 3.9 or later. The [PDF check](paper/README.md) requires Python 3.11+, ReportLab 4.4.10 and pypdf.

```sh
git diff --exit-code 554737d -- src spec reports/final-checks.json
shasum -a 256 -c paper/sources.sha256
python3 paper/audit.py
make -C paper check
```

<details>
<summary><strong>All 11 SHA-256 manifests &amp; full simulator replay commands</strong></summary>

<br>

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
```

[The paper audit](paper/audit.py) includes these individual checks.

```sh
python3 verification/bench/audit_results.py
python3 verification/priority3/results.py
python3 verification/board_audit.py
python3 docs/figures/pi3.py --check
```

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

</details>

[Demo script](docs/video_script.md) · [Burst generator](tools/stream.py) · [Release checks](reports/release-check.md) · [Board guide](docs/arty.md) · [Pinout](docs/info.md) · [Credits](NOTICE)
