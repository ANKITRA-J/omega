# Omega

[![GDS](https://github.com/ANKITRA-J/omega/actions/workflows/gds.yaml/badge.svg?branch=main)](https://github.com/ANKITRA-J/omega/actions/workflows/gds.yaml)
[![Tests](https://github.com/ANKITRA-J/omega/actions/workflows/test.yaml/badge.svg?branch=main)](https://github.com/ANKITRA-J/omega/actions/workflows/test.yaml)
[![Docs](https://github.com/ANKITRA-J/omega/actions/workflows/docs.yaml/badge.svg?branch=main)](https://github.com/ANKITRA-J/omega/actions/workflows/docs.yaml)

**Omega keeps a faulty protocol program from disrupting the others.**

[Judges: start here](#main-results) · [Showcase](https://omega-asic.pages.dev/) · [Live GDS viewer](https://ankitra-j.github.io/omega/) · [Paper (PDF)](paper/Omega.pdf) · [Tutorial](docs/tutorial.md) · [Open issues](#limitations-and-open-issues) · [AI use](AI_USE.md)

I built Omega as a four-engine programmable I/O processor for Tiny Tapeout. In a 60 MHz Arty A7 test, one program tried to drive an open-drain pin high during I²C and SPI transfers with on-FPGA peers. Omega blocked the drive, released the offending engine's pins and recorded the fault. Both transfers finished correctly in [all six injections](reports/board_60mhz/pi3-veto-60mhz.jsonl).

This protects pin ownership. Programs sharing a full queue [can still delay each other](reports/concurrency/).

[![Omega layout with four instruction SRAMs and a trace SRAM](reports/final-layout.png)](https://ankitra-j.github.io/omega/)

*Archived IHP SG13CMOS5L layout `70f155b9…`, 8 × 4 Tiny Tapeout tiles. Click for the separate hosted build. No fabricated Omega silicon yet.*

## Main results

| Evidence | What I verified |
|---|---|
| [60 MHz ASIC · extracted timing sign-off](#asic-timing-and-layout) | Three corners, **+16.9 ps** minimum hold slack, zero max-slew warnings, **10/10** prechecks. Separate [hosted CI](docs/ci-replay.md) passed **6/6** jobs at `11d9c75`. |
| [60 MHz Arty A7-35T · Vivado](#60-mhz-on-pi3) | **182/182** expected outcomes on `pi3`, including **18/18** clean, veto and recovery cases with FPGA peers. |
| [60 MHz feed to order · RTL simulation](#deterministic-latency-and-bring-up-readiness) | **305 clocks** (5.083 µs) for all 1,024 replies to 5,120 synthetic quotes. Zero jitter, false orders or dropped qualifying orders. |
| [36 MHz external devices · openXC7](#physical-ethernet-phy-and-spi-flash-36-mhz-openxc7) | **10/10** real 10BASE-T ARP cases over RJ45 and **4/4** read-only Micron flash checks. |
| [36 MHz blind copper test · openXC7](reports/board_blind/) | **30/30** family and **30/30** exact by the [scoring rules](reports/board_blind/scripts/blind_score.py). Omega captured edges. A host classified them before unsealing. |

Badges track `main`. [Recorded results](docs/results.md#hosted-build) are from `11d9c75`. This update uses `[skip ci]`.

### Deterministic latency and bring-up readiness

[![RTL simulation at 60 MHz. All 1,024 responses started after 305 clocks.](reports/feed_bench/latency.svg)](reports/feed_bench/latency.svg)

[Full benchmark](reports/feed_bench/) · [Bring-up and timing checks](#verification)

## What can change in firmware?

I froze the [core at `554737d`](https://github.com/ANKITRA-J/omega/commit/554737d), then added [CAN receive and ACK, USB low-speed interrupt IN and Ethernet ARP](docs/links.md) without RTL changes. The [ARP responder](tools/arp10.py) uses **711 words (1,422 B)** across four engines. [HDLC, MIL-STD-1553B and SWD](reports/extensions/) have separate RTL tests.

In [Blind-30](reports/blind30/README.md), the sealed firmware scored **15/30** on synthetic RTL tasks. Reference timing drift affected the grader. After disclosure, a checker based on the public specifications scored the same programs **30/30** and rejected **39/39** broken controls. Both scores remain archived.

```mermaid
flowchart LR
    H[External SPI host] -->|Load| E[Four engines]
    E <--> Q[Four interval queues]
    E <--> C[Two codecs]
    I[Pin inputs] --> E
    E --> G[Hardware guard]
    G --> P[Pins]
    G -->|Fault| T[Trace SRAM]
```

The guard checks ownership, drive mode and timing on every write. A separate policy monitors observed levels. In [simulation](reports/veto6/), a low pulse that triggered this policy lasted one clock before release.

### Assemble a program

A UART sensor changes speed between bursts. [E0](firmware/autobaud.asm) measures a `0x55` training byte, then queues the next byte with its measured bit time. [E1](firmware/auto_spi.asm) uses that interval to clock SPI.

```text
get
adapt 1
reject
```

E1 fetches the token, halves the interval and stops on invalid timing flags. Run from the repository root.

```sh
python3 tools/omega.py firmware/auto_spi.asm
python3 tools/demo.py bridge
```

[Write a protocol](docs/tutorial.md) · [ISA](docs/architecture.md#execution) · [Opcodes](spec/interval.yaml) · [Assembler](tools/omega.py) · [Examples](firmware/) · [Loading](docs/info.md#how-to-test) · [Host commands](docs/architecture.md#host)

### Programmable I/O comparison

| Resource | Omega | [RP2040 PIO block](https://datasheets.raspberrypi.com/rp2040/rp2040-datasheet.pdf) | [TI AM335x PRU-ICSS](https://www.ti.com/lit/ug/spruh73q/spruh73q.pdf) |
|---|---|---|---|
| Instruction memory | 4 × 256 × 16 bits = 2 KB | 32 shared 16-bit words | 8 KB per PRU |
| Pin control | Hardware veto per owner | Pin mapping and priority | Direct output register |
| Data exchange | Queues carry byte and interval | TX/RX FIFOs | Shared RAM |
| Capture | 512 × 32-bit trace SRAM | Input shifting to FIFO | Input capture and RAM |
| CRC and bit stuffing | Two assignable hardware codecs | Program or host | Firmware |

I compared the named blocks only, without benchmarking speed.

## ASIC timing and layout

The [frozen layout](reports/final-checks.json) passed [precheck](reports/final-precheck.xml) with zero routing DRC and antenna violations. [Extracted timing](docs/results.md#extracted-timing) uses ±5% derating and 0.250 ns clock uncertainty.

## Hardware experiments

### 60 MHz on pi3

[Five workloads](reports/board_60mhz/) ran at 60 MHz under Vivado 2026.1. The Pi drove UART and host SPI wires. JD was unconnected. I did not scope the UART rate.

| Workload | Cases | Peer or connection |
|---|---:|---|
| [Concurrent guard](reports/board_60mhz/pi3-veto-60mhz.jsonl) | 18/18 | FPGA I²C target, SPI controller and P7 monitor |
| [UART to SPI](reports/board_60mhz/pi3-link-60mhz.jsonl) | 30/30 | FPGA pad readback, four expected rejects |
| [CAN RX + ACK](reports/board_60mhz/pi3-can-60mhz.jsonl) | 39/39 | 500 kbit/s single-ended JA3 → BCM9 → JB3 copper loop |
| [USB low-speed IN](reports/board_60mhz/pi3-usb-60mhz.jsonl) | 72/72 | FPGA host at 1.5 Mb/s |
| [Ethernet ARP](reports/board_60mhz/pi3-arp-60mhz-10mbps.jsonl) | 23/23 | FPGA peer at 10 Mb/s |

Omega validates ARP requests and builds replies including FCS. **The Manchester XOR is external to Omega.** The [FPGA wrapper](reports/board_60mhz/wrappers/arty_arp_peer_60.v) combines P2 data and P3 phase. P7 enables transmission.

### Physical Ethernet PHY and SPI flash (36 MHz, openXC7)

These separate [external-device builds](reports/board_phy/) ran at 36 MHz under openXC7, whose [clock-delay estimates](docs/results.md#fpga-timing) are incomplete.

- **Ethernet, `pi7`.** An MII buffer connected Omega to a TI DP83848J PHY, RJ45, Cat5e/6 and an ASIX AX88179 NIC. [Four replies and six silent cases](reports/board_phy/eth_arp_pi7_v2.jsonl) passed. `arping` took 1.134 ms and `ip neigh` reported `REACHABLE`. [Packet capture](reports/board_phy/eth_arp_pi7_v2.pcap)
- **Flash, `pi3`.** The [Micron N25Q128_3V](reports/board_phy/qspi_final.jsonl) returned a 20-byte ID, `SFDP` and status. Chip select stayed high in the negative control.
- **Blind capture, `pi3`.** I sealed the [answers](reports/board_blind/) before capture and classified traces offline before unsealing.

<details>
<summary>Bugs caught in simulation and live bring-up</summary>

- Icarus caught truncated `6'd64` in MDIO. I widened the counter to seven bits. Yosys flagged mixed resets on `mdio_oe`. Ethernet seed 1 missed timing by 0.11 ns. Seed 2 reached 39.78 MHz. Synthetic UART tests exposed a baud tie-break error.
- On `pi3`, `eth1` stayed down even with the lab image. On `pi7`, an [odd-nibble DP83848J preamble drop](reports/board_phy/eth_arp_pi7_v1_nibble_shift.jsonl) shifted frames. SFD locking restored alignment. A 72-byte length check excluded background DHCP/mDNS.
- Eight dummy clocks with chip select high cleared the `STARTUPE2` startup gate after flash returned `0xff`.
- In blind round 1, the guard vetoed `pin 0 z` without an owner on cycle 1. I removed that instruction and ran a fresh sealed round.

</details>

## Verification

| Evidence | Result |
|---|---|
| [Bring-up · RTL simulation](reports/tt_bringup/) | All six guard causes, four SRAM banks and four queues exercised on simulated pins; replayed verbatim in [MicroPython 1.29.0](reports/tt_bringup_mpy/). |
| [Host SPI · gate-level SDF](reports/tt_mux_timing/) | Last passing modeled round-trip delay, slow corner **7.682 ns**. |
| [Concurrency · RTL simulation](reports/concurrency/) | **416** comparisons matched the solo lane exactly. In **32** others, competing writes to the same queue stretched intervals by up to **8 clocks**. |
| [Guard · RTL simulation](reports/veto6/) | **6,000/6,000** pairs across six causes. Zero disturbed SPI transfers out of **24,000**. |
| [Mutations · simulation and formal](reports/competition/priority3/README.md) | **2,873/2,873** accounted for. Tests detected 2,725 and proofs established 148 equivalences. |

[Verification write-up](reports/competition/README.md) · [Guard and queue proofs](formal/bounds/) · [Claim audit](paper/AUDIT.md) · [All results and traces](docs/results.md)

## Limitations and open issues

- **VPWR failed.** VGND passed. [Hosted estimates](https://github.com/ANKITRA-J/omega/actions/runs/52616370422/job/163125822150) of 23.7 mW, 0.215 mV drop and 0.226 mV rise used trimmed SRAM obstructions. [Frozen diagnostics](docs/ci-replay.md#supply-geometry-and-diagnostic-ir-drop) gave 0.244/0.236 mV. [IR drop remains unverified](BUGS.md) with the original SRAM abstracts.
- **Strict SRAM device LVS failed.** [IHP #239](https://github.com/IHP-GmbH/IHP-Open-PDK/issues/239) and [PR #1121](https://github.com/IHP-GmbH/IHP-Open-PDK/pull/1121) document library issues. Fast SRAM uses −55 °C versus −40 °C for logic.
- No differential CAN transceiver, USB enumeration or IP stack. ARP handles one request per load. [All open issues](BUGS.md)

## Reproduction

```sh
python3 paper/audit.py
python3 reports/concurrency/check.py
python3 reports/veto6/check.py
```

[Checksums and replays](docs/results.md#reproduction) · [Build](docs/build.md) · [Board guide](docs/arty.md) · [AI use](AI_USE.md) · [Apache-2.0](LICENSE)
