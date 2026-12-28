# Omega results on frozen silicon inputs

[Reproduce the runs](../../docs/competition.md) · [Board runs](../board/README.md) · [Open issues](../../BUGS.md) · [Physical evidence](../README.md) · [Log hashes](evidence.sha256)

The tested RTL, ISA, configuration and archived sign-off report match `554737d`. The [freeze check](freeze.log) also read the filled layout and matched its full digest. The 60 MHz results come from the archived extraction. No new route, precheck or static timing run was needed for this firmware experiment. Device LVS and VPWR remain open.

Run `python3 verification/bench/audit_results.py` from the root to verify both manifests, decode the capture and recompute fault and mutation totals. The [bitstream hashes](bitstreams.sha256) identify the two local Arty files. They do not attest to programming or live traffic.

## A fault during two simultaneous buses

![Pin capture showing the P7 release and IRQ while SPI and I²C are active](concurrent.svg)

E0 measures the UART training byte and receives C7. E1 addresses 0x52 and sends C7 while the target stretches SCL. E2 replies A5, C3, 25 on SPI. E3 attempts to drive its open-drain P7 high. The guard releases that output and raises IRQ at sample 2197. The recorded word 0x2c100575 identifies cause 2, engine 3, PC 4. The host aborts after reading the result.

[Eight matched pairs](concurrency.log) cover four UART periods and both address ACK and NACK. Every cycle of P0–P6 levels, drive and enables matched the corresponding benign run. The [CSV](concurrent.csv) stores changes and endpoints for the 97-clock ACK example. The [test](../../verification/bench/concurrency.py) compares the uncompressed samples. The image uses 24, 42, 12 and 6 words across the four 256-word memories. The boot image contains 91 frames before the optional initial abort.

The [Arty wrapper](../board/veto_wrapper/arty_veto.v) recorded clean, veto and recovery at four requested rates. Its peer counter reads 82 on veto. The live firmware adds two instructions before the violation and reports `0x2c180613` at PC 6. The cycle numbers above refer to simulation.

## Evidence levels used here

These local labels describe what was observed. They are per workload. A routed chip or an FPGA bitstream alone does not qualify a workload for a higher level.

| Level | Required evidence | Current scope |
|---|---|---|
| E0 | Proposed behavior or untested role | Unverified extensions listed in [open issues](../../BUGS.md) |
| E1 | A program assembles within the device limits | All burst lengths 1–256 |
| E2 | Digital RTL output decoded externally | Finite schedules and symbol replay |
| E3 | RTL reacts to varying inputs with a checked result | Adaptive bridges, interactive peers, input-driven monitors |
| E4 | Checked propagation-delay gate replay on all three extracted corners | SPI mode 0 target below and the [original burst](../timed-final.txt) |
| E5 | Recorded physical board loopback | [Concurrent veto](../board/pi3-concurrent-veto.jsonl) with same-FPGA I²C, SPI and P7 peers |
| E6 | Recorded exchange with a separate physical peer | [Pi host SPI and UART link](../board/README.md). JD had no external receiver capture. |
| E7 | Independent reproduction with retained external captures and inputs | Pending |

## What the 25 examples actually do

The [link tests](../../docs/links.md) run CAN and USB at 60 and 36 MHz and Ethernet at 60 MHz. [Icarus](bus.log) exercises the additional [Arty build](arty-bus.json) at its digital interfaces. This adapter has no live trial.

Rows count applications, including one learning exercise. They carry no compliance or ranking claim. The [driver](../../verification/bench/chip.cpp) loads 48-bit frames through ASIC pins and samples digital outputs with behavioral SRAM. Peer and decoder code is separate from the firmware. Both were developed with AI assistance. Electrical drive strength, line contention and analog behavior are outside this model.

| Application | Level | Observed result and boundary |
|---|---|---|
| UART | E3 | [Training and translation](stream.log) with a clean 0x55 preamble. Rate can change between bursts. |
| SPI | E4 | [Mode 0 target](timed.log) replies with the previous byte. The separate [controller bridge](stream.log) was tested at RTL. |
| I²C | E3 | [Target 0x52](peers.log) passed 12 one-register writes with stretch, repeated START, read, NACK and STOP. Six other addresses got NACK. [Controller](concurrency.log) handles address ACK/NACK. |
| JTAG | E3 | [Reset and IDCODE scan](scan.log) against a simulated TAP. Host checked five reads and five invalid low bits. |
| SWD | E3 | [DP read](scan.log) assumes SWD mode. Five reads, five bad parities checked on host. WAIT and FAULT raised indications without retry. |
| PS/2 | E3 | [Input to SPI](peers.log) for 24 good frames. Suppressed 72 malformed frames in the observation windows. |
| 1-Wire | E3 | [Single-drop READ ROM to SPI](rom.log). Two valid ROMs, two host CRC failures, one absent device. |
| I²S | E2 | [Three one-shot stereo pairs](pattern_check.log), 16 bits per channel. |
| LIN | E3 | [One preconfigured ID per program](lin.log). Nine responses at 3,125, 3,750 or 6,250 clocks per bit. Fifteen bad or unmatched headers suppressed. |
| DMX512 | E2 | [Short digital frames](pattern_check.log) of 2, 4 and 8 channels. |
| DALI | E2 | [Forward word](frames.log) with Manchester half-cell and idle checks. |
| Microwire | E3 | [x16 READ](edges.log) at address 0x15. Four returned words and a bad dummy bit. |
| NEC IR | E2 | [Digital envelope](pattern_check.log) without optical carrier. |
| RC-6 IR | E2 | [Mode 0 envelopes](edges.log) with both toggle values. |
| Wiegand | E2 | [26-bit output](pattern_check.log) with parity. |
| SENT | E2 | [Two six-nibble messages](frames.log) with status, tick and CRC checks. |
| TDM | E2 | [Four 8-bit slots](frames.log) and frame sync. One frame. |
| CAN 2.0A | E3 | [Base data RX and ACK](links.log) at 125, 250 and 500 kbit/s. Per clock configuration, 383 ACKs and 221 negative cases. [TXD frames](frames.log) remain a separate example. No arbitration or external transceiver. |
| WS2812-style | E2 | [One GRB pixel](edges.log) with measured high widths of 20/38 clocks per 75-clock symbol. |
| Quadrature | E3 | [x1 direction history](edges.log) for four sequences plus missing-edge timeout. Host can calculate displacement. |
| DShot600 | E2 | [Four finite transmissions](pattern_check.log). No ESC attached. |
| S/PDIF | E2 | [Stereo frame](symbols.log), 20-bit samples, preambles and parity. No continuous block or clock recovery. |
| USB low speed | E3 | [Configured interrupt IN](links.log) with ACK-driven toggle, retry and NAK. Per clock configuration, 91 polls and 143 ignored requests. [Earlier symbols](symbols.log). No enumeration or PHY. |
| Ethernet at 10 Mb/s | E3 | [24 dynamic ARP replies and 72 drops](links.log) with aligned Manchester input, RX valid and external TX XOR. [Original finite replay](ethernet.log) still has a capacity limit. No PHY or network trial. |
| Pulse learning | E2 | [Host learns two exact widths](pattern_check.log) from synthetic edges and compiles a held-out message. This is a public exercise. |

## Priority 3 · Mutation and formal checks

[Full report, proof assumptions and per-variant logs](priority3/README.md) · [Recounted results](priority3/summary.log) · [Regression log](priority3/baseline.log)

All 2,002 engine variants reproduced their original outcomes and first mismatch cycles. Additional tests caught 286 of 329 survivors. The other 43 passed an inductive equivalence check. The raw detection rate rose from 83.57% to **97.85%**. Simulation survivors are retained in the raw CSVs even when a separate proof establishes equivalence.

| Source | Tested | Killed | Proven equivalent | Unresolved | Invalid | Timeout |
|---|---:|---:|---:|---:|---:|---:|
| Engine | 2,002 | 1,959 | 43 | 0 | 0 | 0 |
| Guard and policy | 94 | 93 | 1 | 0 | 0 | 0 |
| Fabric | 93 | 93 | 0 | 0 | 0 | 0 |
| Codec | 217 | 200 | 17 | 0 | 0 | 0 |
| Host | 467 | 380 | 87 | 0 | 0 | 0 |
| **Total** | **2,873** | **2,725** | **148** | **0** | **0** | **0** |

The proofs assume a synchronous two-state model and reset. Guard rules are static. The additional [timeout proof](priority3/timeout.log) checks queue stalls, final-cycle grants, WAIT expiry and recovery on restart. Run `python3 verification/priority3/results.py` to join the saved logs by digest, or `sh verification/priority3/run.sh` to rerun the campaign. This scope covers selected mutation sites and module interfaces.

## Stress and verification

| Run | Measured result | Scope |
|---|---|---|
| [SPI](spi.log) | 100,000 CS-bounded transactions, 800,000 bits each way in 30,547,008 clocks | Five half-periods. Separate missing-clock timeout released MISO. |
| [Burst sweep](stream.log) | 35 runs across eight sizes. Four 256-byte runs passed, including ±6 clocks per bit at a 120-clock nominal period. | E2 source and E3 pin-readback CRCs matched a host calculation. Maximum assembled words per lane over all lengths were 75, 69, 58, 61. |
| Paired fault trials [0](containment-0.log) · [2500](containment-2500.log) · [5000](containment-5000.log) · [7500](containment-7500.log) | 10,000 pairs, 120,871,301 cycles compared. 2,000 per cause. IRQ appeared 9 or 12 cycles after the external trigger. | Separate UART to SPI audit workload. One E3 instruction differs per pair. Ownership, illegal high, low limit, minimum width and turnaround. Verified SPI bytes, edge spacing, CRC and fault attribution. [Example trace](veto.csv). |
| [Instruction model](reference-timers.log) | 10,049 cases, 3,223,000 matched cycles, 33 operations | 10,000 seeded programs plus 49 directed cases. Single lane, fixed input and ready queues. [Before timer cases](reference.log). |
| [Queue reference](fabric.log) | 100,005 cycles, all 16 routes, 133,758 accepted, 133,352 received, 406 discarded at reset, 72,306 full stalls | Four Python deques against fabric RTL in Icarus. Separate from the instruction comparison. |
| [Initial mutants](mutants-first.csv) → [timer cases added](mutants-timers.csv) | Same 2,002 variants. Kills increased from 1,455 to 1,673 (83.57%). 329 survived. | [41 programs](mutations.log) then [81](mutations-timers.log). Temporary engine assignment changes only. No invalids or timeouts. This earlier run predates the [Priority 3 follow-up](priority3/README.md). |
| [Additional formal checks](formal.log) | Policy and codec base, induction and cover passed at depth 6 | Selected state transitions, masks, CRC updates, start and kill behavior. Covers establish reachability. |
| [SPI delay replay](timed.log) | 8-frame pilot then 257 frames at 16.666 ns in RTL and each extracted corner. Every previous-byte value checked. | One mode 0 scenario per corner. Icarus propagates instrumented delays. Setup and hold remain [STA results](../extracted.csv). |
| [Blind harness](challenge.log) | Five practice vectors passed. Three broken programs and a mismatched digest rejected. | Practice only. The later [Blind-30 archive](../blind30/README.md) retains the 15/30 sealed score and the separate 30/30 public-contract audit. |
| [Hardware runner](host_check.log) | Four host-side unit tests passed | Mocked I/O in this test. The [pi3 runs](../board/README.md) have a separate manifest. |

## Log provenance

[Baseline](baseline.log) and [parity retry](parity.log) cover the starting revision. [Release](release.log) runs both simulators, nine negative controls, lint, self-test, Arty simulations and extra formal checks. [Regression](regression.log) is a fresh checkout of the staged inputs running the shorter competition suite. [Assembler](assembly.log), [resource limits](check_tools.log) and [build diagnostics](build.log) are included. Verilator ignores two SRAM startup `#0` delays in the cycle bench. Icarus printed version-query diagnostics but ran the tests.

The published extracts omit compiler command lines, normalize local paths and trim whitespace. The initial parity build failed on a path with spaces. Its retry passed from a space-free environment. The slow SPI run and separate typical/fast run used the same checked input hashes and transaction sequence. The timed log combines the individual simulator outputs. Different final line numbers reflect the later addition of pilot reporting to the testbench. Large generated builds and local scratch logs remain outside Git.
