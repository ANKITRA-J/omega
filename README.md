# [Omega](https://github.com/ANKITRA-J/omega)

**Four-engine programmable I/O processor on Tiny Tapeout 8×4 (`IHP SG13CMOS5L`).**

Private 256-word instruction stores per engine, interval-carrying queues, and a hardware pin guard. In **six fault trials at 60 MHz** on an Arty A7-35T, the guard blocked a forbidden drive while concurrent I²C and SPI transfers delivered the expected bytes.

| ASIC Timing (Extracted) | Arty A7-35T (60 MHz) | Mutation Closure | Feed Bench (RTL) | Omega Physical Checks |
|---|---|---|---|---|
| **60.0 MHz** · 3 corners<br>±5% derate · min hold +16.9 ps | **182 / 182** records<br>5 live wrappers on `pi3` | **2,873** mutants<br>2,725 killed · 148 equiv | **305 clk** (5.083 µs)<br>0 jitter · 1,024 replies | **10 / 10** precheck<br>Boundary LVS · 45,078 nets |

> Frozen RTL core `554737d` · Top `tt_um_ankitraj_interval` · [Showcase site](https://omega-asic.pages.dev/) · [Live GDS viewer](https://ankitra-j.github.io/omega/) · License [Apache-2.0](LICENSE) · [AI disclosure](AI_USE.md) · [Extra strict SRAM checks open](#limitations-and-open-issues)

---

## Start here for judges

| Question | Primary link | What you will see |
|---|---|---|
| How does it work? | [Technical paper](paper/Omega.pdf) · [Architecture](docs/architecture.md) | 21-page report, private SRAMs, interval queues and guard rules |
| What ran on hardware? | [Live 60 MHz logs](reports/board_60mhz/) · [Results](#60-mhz-on-pi3) | Five workloads on `pi3`, physical paths and FPGA peers |
| What is proved? | [Formal proofs](formal/bounds/) · [Verification](#verification) | Release on the deciding edge and conditional queue isolation |
| What else can the frozen core do? | [Extra protocols](reports/extensions/) · [Blind-30](reports/blind30/) | HDLC, 1553B, SWD pairs, feed bench and both exam grades |
| Interactive viewer & checks? | [Showcase site](https://omega-asic.pages.dev/) · [Live GDS viewer](https://ankitra-j.github.io/omega/) · [Claim audit](paper/AUDIT.md) | Custom plot/ISA web app, GitHub Pages chip viewer, hashes and PDF check |
| Hosted CI status? | [6/6 green (`11d9c75`)](https://github.com/ANKITRA-J/omega/actions/runs/52616370422) · [CI replay](docs/ci-replay.md) | `docs`, `test`, `gds` (`0.215`/`0.226 mV` drop), `precheck`, `gl_test` (13/13), `viewer` |
| What remains open? | [Limitations](#limitations-and-open-issues) · [Open issues](BUGS.md) | Strict device LVS, VPWR, IR drop and experiment boundaries |

| Filled ASIC layout (`IHP SG13CMOS5L`) | Concurrent veto (`RTL simulation`) |
|---|---|
| [![Filled layout with four instruction memories and one trace memory](reports/final-layout.png)](reports/final-layout.png) | [![P7 releases at IRQ while SPI and I²C continue](reports/competition/concurrent.svg)](reports/competition/concurrent.svg) |
| [Live GDS viewer](https://ankitra-j.github.io/omega/) · [10/10 precheck](reports/final-precheck.xml) · [Zero DRC & antenna](reports/final-checks.json) | [Paired sim](verification/bench/concurrency.py) · P7 releases at cycle 2,197; P0–P6 match control |

<details>
<summary><strong>Preview capture &amp; experiment plots</strong> (CAN, USB, ARP, UART, Veto, Feed latency, SPI mux)</summary>

<br>

- **60 MHz Arty captures** — [CAN](docs/figures/can.svg) · [USB](docs/figures/usb.svg) · [ARP](docs/figures/arp.svg) · [UART](docs/figures/uart.svg) · [Veto](docs/figures/veto.svg) · [Figure notes](docs/figures/README.md) · [Demo script](docs/video_script.md)
- **Feed-to-order latency (RTL sim)** — [![Feed latency histogram](reports/feed_bench/latency.svg)](reports/feed_bench/latency.svg)
- **SPI mode 0 external delay budget (SDF gate-level)** — [![SPI mux delay budget](reports/tt_mux_timing/mux_budget.svg)](reports/tt_mux_timing/mux_budget.svg)

</details>

---

## Hardware experiments

### 60 MHz on pi3

**182/182 records** met the test scripts’ criteria on an Arty A7-35T (`XC7A35T`), including deliberate faults and expected silence. Five wrappers ran the same frozen core; the sixth (`arty_bus`) has timing evidence only because JD was unconnected on `pi3`.

| Workload | Cases | Measured result | Signal path |
|---|---:|---|---|
| [Concurrent veto](reports/board_60mhz/pi3-veto-60mhz.jsonl) | 18/18 | 57.6 kbaud–1 Mbaud (clean, veto, restart); both transfers active at every IRQ; zero forbidden P7 drives | Pi UART + JA SPI; I²C, SPI & P7 peers in FPGA |
| [UART to SPI](reports/board_60mhz/pi3-link-60mhz.jsonl) | 30/30 | 26 accepted, 4 rejected; 12/12 pattern and fault trials at 1 Mbaud passed | Pi UART + JA SPI; FPGA readback of JD pads |
| [CAN Mode 1](reports/board_60mhz/pi3-can-60mhz.jsonl) | 39/39 | 16 ACKs (120 clocks, 500 kbit/s); 23 silent including all 15 single CRC-bit flips | Single-ended copper `JA3 → BCM9 → JB3` |
| [USB low-speed IN](reports/board_60mhz/pi3-usb-60mhz.jsonl) | 72/72 | 28 replies including retries, 44 silent; turnaround 141–143 clocks at 1.5 Mb/s | Digital host peer in FPGA |
| [Ethernet ARP](reports/board_60mhz/pi3-arp-60mhz-10mbps.jsonl) | 23/23 | 6 replies (72 B, verified FCS, 3,456 clocks at 10 Mb/s), 17 drops | Digital wire peer in FPGA |

> **Key notes:** IRQ fired at I²C count `82` (`trace 0x2c180613`: cause 2, E3, PC 6). CAN ACK started `+4` clocks (`66.7 ns`, 3.3% of a bit) into its slot; delimiter sampled recessive. Requested UART rate `1.260 Mbaud` passed and `1.275 Mbaud` rejected (wire baud was not independently scoped). The earlier [36 MHz campaign](reports/board_links/) recorded **137/137** cases with byte-identical ARP replies at 6 clocks/bit (`6 Mb/s` vs `10 Mb/s`).

### FPGA timing comparison

[Vivado 2026.1](reports/board_60mhz/timing/) targeted **60.0 MHz** on every build (Enterprise 60-day evaluation license). [openXC7 estimates](docs/arty.md) targeted 25 MHz (link, veto) or 36 MHz (others). All six Vivado builds met internal setup and hold with zero unconstrained internal endpoints; `.bit` files stay outside Git with [full SHA-256 digests](reports/board_60mhz/bitstreams.sha256) and [five JSON inputs](reports/board_60mhz/inputs/) archived.

| Wrapper | openXC7 est. (MHz) | Vivado est. (MHz) | Setup slack (ns) | Hold slack (ns) |
|---|---:|---:|---:|---:|
| Bus | 47.83 | 60.08 | +0.021 | +0.036 |
| Link | 50.05 | 60.50 | +0.138 | +0.015 |
| CAN | 48.89 | 60.63 | +0.174 | +0.061 |
| Veto | 44.42 | 61.37 | +0.372 | +0.024 |
| ARP | 41.99 | 61.81 | +0.487 | +0.021 |
| USB | 41.77 | 62.21 | +0.591 | +0.024 |

<details>
<summary><strong>Earlier 25 MHz Arty campaign &amp; concurrent veto (openXC7, <code>pi3</code>)</strong></summary>

<br>

The earlier [25 MHz burst campaign](reports/board/README.md) (`IDCODE 0x362d093`, image digests beginning `cb033346` and `fd00d3d0`) used userspace SPI over JA1–4 and UART over `/dev/ttyUSB1`.

| Measurement | Observed result | Evidence |
|---|---|---|
| Valid transfers | 1,309/1,309 bursts (10,472 payload bytes, 0 errors/retries) | [Six-log inventory](reports/board/README.md) |
| Out-of-range requests | 27/27 rejected (`0x9bbd0050`; E0–E3 codes 13, 11, 11, 9) | [Rate](reports/board/pi3-rate-ceiling.jsonl) · [Fine](reports/board/pi3-cliff-fine.jsonl) · [Extended](reports/board/pi3-extended.jsonl) |
| Boundary & endurance | 72/72 patterns and 1,050/1,050 endurance bursts (included above) | [Extended run](reports/board/pi3-extended.jsonl) |
| Recovery | 115,200 baud passed after 921,600 reject and trace wrap (`0x90`) | [Runner](reports/board/scripts/pi3_extended.py) |

The [offline audit](verification/board_audit.py) recomputes 1,306 valid CRC pairs and 26 full rejections; four recovery entries retain status/verdict without raw CRC pairs.

![Full requested baud sweep and expanded 500k to 550k transition region](reports/board/pi3-cliff.svg)

Fastest observed pass: **520,000 baud** (`48.08` clocks/bit, 0.16% below the `25 MHz / 48 = 520,833.33` bound). Lowest observed rejection: **525,000 baud** (`47.62` clocks/bit).

In the [25 MHz concurrent veto run](reports/board/pi3-concurrent-veto.jsonl) (image `ac8539bf…`, openXC7 estimate `44.42 MHz`), **12/12 cases** passed across 57.6k–460.8k baud with SPI reply `0xa5c325`, I²C address `0xa4`, both ACKs low, one STOP, 230-clock stretch, zero forbidden P7 drives, IRQ at I²C count `82`, clean status `0x00000094`, and veto status `0x20000054` (`trace 0x2c180613`).

</details>

---

## Additional experiments (separate from board totals)

All four rows below ran on the frozen RTL/netlist at `554737d` with zero RTL edits and remain strictly separate from the live `pi3` hardware totals above.

| Experiment | Tier | Recorded result | Scope boundary |
|---|---|---|---|
| [Feed-to-order micro-benchmark](reports/feed_bench/) | Verilator RTL (60 MHz) | **5,120** synthetic 7-byte quotes, **1,024/1,024** replies, 0 false/dropped/wrong; constant **305 clk (5.083 µs)**, 0 jitter; 0 drive/enable diff vs E3 fault across 13.76M cycles; 4/4 peer controls rejected | Synthetic digital protocol; not an exchange feed, NIC or hardware capture |
| [Extra protocol suite](reports/extensions/) | Verilator RTL (60 MHz) | HDLC (`104`), MIL-STD-1553B RT (`93`), SWD read-only (`72`) = **269** sessions + **8** matched 3-protocol + E3 veto pairs (8,680 clocks each) | Sampled digital subsets; no analog coupling or full standards stacks |
| [Tiny Tapeout bring-up self-test](reports/tt_bringup/) | Pre-silicon Verilator shim | [RP2040 MicroPython host](bringup/tt_host.py) passed verbatim: `0x4f4d`, bad CRC-32 reject, `4×255` SRAM words, `Q0..Q3`, trace wrap, CRC-16 `0x29b1`, vetoes `1–6`, recovery (`28,946,520` clk) | Mocked `machine.Pin`/`sleep_us`; not run on physical RP2040 or fabricated die |
| [SPI external mux delay sweep](reports/tt_mux_timing/) | 3-corner SDF gate-level | Host SPI mode 0 round-trip (`ui_in` + `uo_out`): slow **7.682 ns**, typ **9.410 ns**, fast **10.464 ns** (41 points/corner, Icarus Verilog 13.0) | SPI mode 0 simulated margins only; not silicon mux data or CAN/USB/ARP gate-level |

---

## Design

Each of the four engines executes 16-bit instructions from a private 256-word single-port SRAM and exchanges bytes plus measured intervals over 4-entry FIFOs (`16` entries total). A shared guard checks every pin update for ownership, open-drain limits, and timing rules; a 512×32 circular trace records events and faults.

- **Frozen identifier:** Verilog top remains `tt_um_ankitraj_interval` to preserve the 60 MHz checkpoint (simple identifiers exclude the hyphen in `ANKITRA-J`).
- **Guides:** [Architecture & ISA](docs/architecture.md) · [Firmware](firmware/) · [Burst generator](tools/stream.py) · [Links & bus adapter](docs/links.md) · [Arty wiring](docs/arty.md)

| Interactive RTL firmware (frozen 60 MHz) | Observed in simulation | Remaining scope |
|---|---|---|
| CAN 2.0A data frames | 383 ACKs (125/250/500 kbit/s); 221 silent | Nominal bit rate; no arbitration or error confinement |
| USB low-speed interrupt IN | 91 polls (retry, DATA0/1, NAK); 143 ignored | Preconfigured address & 2 reports; no enumeration/HID |
| 10 Mb/s Ethernet ARP | 24 replies with new FCS; 72 dropped | Single request/run, external Manchester XOR; no PHY/IP |

---

## ASIC timing and layout

[OpenSTA 3.1.0](reports/board/sta_derate_check/README.md) evaluated the filled checkpoint with extracted parasitics, a `16.666 ns` clock, `0.95/1.05` derates, and **`0.250 ns` setup/hold uncertainty** (plus a `0.100 ns` hold-uncertainty comparison run).

| Corner | Setup @ 0.250 ns | Hold @ 0.250 ns | Hold @ 0.100 ns | Max-slew warnings |
|---|---:|---:|---:|---:|
| Slow, 1.08 V, 125 °C | +1.206608 ns | +0.420016 ns | +0.570016 ns | 0 |
| Typical, 1.20 V, 25 °C | +5.986198 ns | +0.172049 ns | +0.322049 ns | 0 |
| Fast, 1.32 V, −40 °C | +8.527636 ns | +0.016895 ns | +0.166895 ns | 0 |

Zero setup, hold, slew, capacitance, fanout, DRC, and antenna violations at every corner. [Precheck](reports/final-precheck.xml) passed **10/10**. [Metal audit](reports/final-metal.txt): `45,078 / 45,078` distinct clusters. [Boundary LVS](reports/final-boundary.txt): match (SRAM interiors excluded). Filled GDS SHA-256: `70f155b9db61f9bfaaff4f85eb8ef000f6ba2a178b6bdfa9de901a5ba5338ce2`.

---

## Verification

| Suite | Outcome and scope |
|---|---|
| [Blind-30 at `5a13741`](reports/blind30/README.md) | **15/30 sealed** (89/123 cases). Post-disclosure contract checker passed **30/30** (123/123) on identical firmware and rejected **39/39** broken controls. Both grades preserved; synthetic agent-authored tasks. |
| [Functional campaigns](reports/competition/README.md) | 100,000 simulated mode 0 SPI exchanges, 10,000 paired fault trials, and [gate-level replay](reports/competition/timed.log) of 257 SPI frames per extracted corner. |
| [Mutation & formal](reports/competition/priority3/README.md) | Of 2,873 selected mutants across five modules: **2,725** killed, **148** formally proven equivalent, **0** unexplained. |
| [Guard & queue proofs](formal/bounds/) | Release on the deciding edge, six reachable veto causes, and four per-destination queue proofs under equal destination traffic. |
| [Checker audit](reports/meta-check.txt) | 8/8 forced-acceptance probes detected, zero escapes on small connectivity/timing fixtures. |

---

## Limitations and open issues

- **Extra strict device LVS inside unmodified IHP SRAM macros (beyond TT CI).** Every check on Omega's own logic, wiring, RTL and timing passes (`6/6` hosted CI green on `11d9c75`, `10/10` precheck, `45,078/45,078` nets, `57`-circuit boundary LVS). Our stricter KLayout device-level LVS inside the [unmodified SRAM macros](reports/sram-controls.json) fails on `lvsres` (`21` CDL lines) vs `res_metal1/2/3`, and after class mapping (with `1 nm` width and rewired-pin negative controls) measures `0.20 µm` drawn array `Metal2`/`Metal3` segments versus `0.26 µm` in CDL. The four `reference_only_circuits` are instantiated and agree after flattening; the two `3.6 µm` `Metal1` paths match six-segment chains. On [IHP-Open-PDK #239](https://github.com/IHP-GmbH/IHP-Open-PDK/issues/239) and open [PR #1121](https://github.com/IHP-GmbH/IHP-Open-PDK/pull/1121), maintainer `sergeiandreyev` reported commercial LVS clean (1 Nov 2024) and confirmed both the `BITKIT_CELL` metal-type bug and the `lvsres` width mismatch (27 Oct 2026, noting CMOS5L shares them). Also note the supplied SRAM fast `.lib` is characterized at `−55 °C` while CMOS5L logic/I/O fast `.lib` is `−40 °C` (both `1.32 V`).
- **VPWR `obsm4` gap & IR drop (unmodified PDK LEF).** `VGND` passes. Magic's `134` overlaps merge into exactly the [49 OpenROAD VPWR regions](reports/power-warnings.log) (`842.6628 µm²`, `0` area difference) crossing `Metal4` `OBS` rectangles between `VDD!` and `VDDARRAY!` with zero `Metal4` drawing, pin or `Via3` underneath. Older OpenROAD releases did not stop on these `OBS` gaps; newer OpenROAD (`26Q4`) halts `IRDropReport` with `PSM-0069`. In CI, `activate_ci_profile()` trims only those bridged power-column spans in copied LEFs (`16` cuts / `275.1552 µm²` on `256×16`, `32` cuts / `550.3104 µm²` on `512×32`, `2/2` negative controls, `0` cuts on rerun) so `IRDropReport` executes — giving **`0.215 mV` `VPWR` / `0.226 mV` `VGND`** in the green hosted CI build (`11d9c75`) and `0.244 mV` / `0.236 mV` in the scratch diagnostic on frozen `70f155b9…`. Original abstracts still fail `VPWR` pending upstream update.
- **External timing unmeasured.** Pmod, UART, LED board delays, connector setup/hold, and FT2232H wire baud remain unmeasured; openXC7 uses an incomplete clock-delay model.
- **Interoperability limits.** CAN used one clock and no differential transceiver; USB had no PHY/enumeration; ARP had no Ethernet PHY/RJ45; JD had no attached peripheral; no board video is archived.
- **Coverage & pre-silicon scope.** Bounded host re-arming, stable bit rate per burst, single-scenario gate replay, pre-silicon ASIC/bring-up/SDF results, and [open bugs](BUGS.md).

---

## Reproduction

Quick offline audit from the repository root (Python 3.9+ for `audit.py`; Python 3.11+, ReportLab 4.4.10 and pypdf for `make -C paper check`):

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
```

Individual offline checks run by [paper/audit.py](paper/audit.py):

```sh
python3 verification/bench/audit_results.py
python3 verification/priority3/results.py
python3 verification/board_audit.py
python3 docs/figures/pi3.py --check
```

Simulation and checker replay (requires Icarus Verilog, Verilator 5.054+, C++20 compiler, KLayout 0.30.14):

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

[Release check](reports/release-check.md) · [Verification guide](docs/competition.md) · [Board guide](docs/arty.md) · [Physical build](docs/build.md) · [Pinout & info](docs/info.md) · [Credits](NOTICE) · [AI disclosure](AI_USE.md)
