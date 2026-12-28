# Priority 3 · Mutation and formal results

The original [timer campaign](../mutants-timers.csv) left 329 engine variants undetected. The new tests detected **286 more**. For the other **43**, SAT proved that the mutated and original engines give the same post-reset outputs under the assumptions below. The engine detection rate rose from 83.57% to **97.85% of all 2,002 variants**. Those percentages include the equivalent variants in the denominator.

## Results by source file

| File | Variants | Killed in simulation | Survived simulation | Proven equivalent among survivors | Unresolved | Invalid | Timeout | Runtime errors |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| [engine.v](engine.csv) | 2,002 | 1,959 | 43 | 43 | 0 | 0 | 0 | 0 |
| [guard.v](guard.csv) | 94 | 93 | 1 | 1 | 0 | 0 | 0 | 0 |
| [fabric.v](fabric.csv) | 93 | 93 | 0 | 0 | 0 | 0 | 0 | 0 |
| [codec.v](codec.csv) | 217 | 200 | 17 | 17 | 0 | 0 | 0 | 0 |
| [host.v](host.csv) | 467 | 380 | 87 | 87 | 0 | 0 | 0 | 0 |
| **Total** | **2,873** | **2,725** | **148** | **148** | **0** | **0** | **0** | **0** |

The CSVs retain raw simulator outcomes. Join [engine proofs](equivalence.csv) and [other module proofs](module-equivalence.csv) by mutated-source SHA-256. In the [summary](summary.log) the column named `survived` counts only cases still unresolved after this join. A kill means the test detected an intentionally introduced defect. This sample cannot establish absence of bugs in the original design.

## Engine tests

The [recheck](recheck.log) reran **every** original variant using all 81 original programs with first-mismatch termination. All digests, outcomes and mismatch cycles match the archive. Only the 329 survivors needed the additional [directed tests](../../../verification/priority3/engine_tb.sv). The [unmodified control](engine.log) completed 214,370 clocks. The 13 long cases each used a matching control. All simulated changes were temporary.

| Original cluster | Newly detected | What changed |
|---|---:|---|
| age | 61 / 61 | First TICK without ANCHOR, consecutive deadlines, then debug pauses of 2^11 through 2^23 clocks. Test each increment mask at its own wrap boundary. |
| rx | 48 / 48 | PACK and UNPACK with opposite CRC bytes and decoded bits across runs, plus sampling around transitions. |
| fetch | 30 / 30 | Program write addresses 0 and 255, refill across high addresses, sequential crossing of 127 and fall-through at 255. |
| divider | 30 / 30 | First elapsed measurement, 4,096-clock divider, MARK and WAIT reload boundaries. |
| Other signals | 117 / 160 | Nested calls, over/underflow, 255-count loops, full delays, clipping, stalled GET/PUT, last-cycle credit, step under pause, elapsed saturation and clock boundaries. |

[All 22 starting clusters](summary.log) are counted separately. The unit bench supplies codec feedback and queue handshakes directly. The codec and fabric also have their own tests. The paused deadlines advance by real simulated clocks without forcing a counter. `oracle81` cycles are zero-based oracle sample indices. Interface vectors use zero-based row numbers. Other engine cycles are elapsed bench clocks, including setup.

## Beyond the engine

[Generator](../../../verification/priority3/modules.py) · [Guard model](../../../verification/priority3/guard.py) · [Scoreboard](../../../verification/priority3/vectors_tb.sv) · [Run log](modules.log)

The additional mutations invert individual assignment bits, including selected combinational outputs, or replace a specific decision expression. A change inside a generate block affects all instances of that line. These pools use different mutation operators from the original engine study. Cross-module kill fractions depend on that selection.

- **Guard and policy.** The model tracks the last time each pad changed. It checks all seven cause values including no fault, priority under simultaneous events, ownership, release, minimum widths, turnaround, maximum low up to 4,095, state transitions and abort masks. It also sends invalid configurations as negative controls.
- **Fabric.** Four Python deques track grants, every valid head and occupancy across all 16 routes, full stalls, simultaneous push/pop and resets. Empty heads are ignored.
- **Codec.** All eight commands, zero and extreme phase lengths, overlap, explicit stuffing slots, bad stuffed bits, kill and restart. The reference schedules edges by absolute time. Destination and action are checked on emit and on reset or kill.
- **Host.** The driver issues 112 frames covering 56 lengths from 0 to 128, including correct retries. It checks the response, the valid/bad pulses and a separate whole-frame CRC calculation using zlib. Packet contents are checked on valid and at reset. Tests exercise the synchronized module boundary.

The [pilot](pilot.log) caught 193 codec and 331 host variants. It missed the first stuffing slot after a clear and skipped output register reset checks. Adding explicit checks caught [seven more codec and 49 more host variants](pilot-changes.csv). Six codec detections and 49 host detections in this increase are module reset-output checks. They do not imply corruption on a live bus. The final rows labelled `reset-ports` also include earlier detections at reset or kill.

## Why the 148 equivalences count

[Engine miter](../../../verification/priority3/equivalence.py) · [Other miters](../../../verification/priority3/module_proofs.py) · [Engine log](equivalence.log) · [Module log](module-proofs.log)

Each SAT comparison reconstructs the exact temporary variant by digest, connects both copies to shared symbolic inputs and adds read-only observations. The initial state and one arbitrary inductive transition are checked in separate branches of one proof. Each branch's premises must be satisfiable. The reset branch establishes the relation after reset. The step branch starts from any related states and must preserve the relation and equality of outputs on the next observation. This proves the invariant for any number of clocks in a two-state synchronous model. Five known failing controls must fail equivalence. An early proof harness failed that self-check, so it was discarded. The released harness uses combinational assertions at the second observation and rejects all five controls.

- **Engine, 43.** The two copies share arbitrary initial contents of the unreset instruction, cache and return storage. Other state is initialized by reset. The partial sum matters only while adjustment is pending (18 reset mutations). Eighteen delay bits and three flag bits are zero by construction. One return-stack bit is unreachable on legal pops, and the minimum of two in-range distances cannot need bit 15. Two prime-counter variants preserve the refill sequence. The XOR variant encodes the original intermediate phase 1 as 3. The proof checks the phase relation, stack bound and all engine output ports.
- **Guard, 1.** Rules must be static, as specified for the active guard. For reserved mode 3, the invariant requires a released pad, zero drive and zero low count. Requests to that pad are denied. Removing one redundant mode check therefore preserves behavior under this assumption. Live rule edits while driving are outside this proof.
- **Codec, 17.** The phase counters and second level can differ while idle. The next two-phase launch overwrites them before use. All visible outputs and the other relevant state agree.
- **Host, 87.** While CS was high, only the visible transmit bit must agree. A new selection reloads the transmit word, count and CRC. Oversized counts can differ above 48 because they remain invalid until the next selection. All output ports agree.

## Timeout and recovery

[Properties](../../../verification/priority3/timeout.sv) · [Base, induction and four covers](timeout.log)

At an eligible blocked GET or PUT, the remaining budget is 65,536 minus the wait count. Each refused attempt decreases it by one. At one remaining attempt a refusal raises fault 11. A grant succeeds even then. A pause without step or a busy codec consumes no attempts. The deadline age continues during pause and saturates. A matching WAIT wins at its boundary. An unmatched WAIT expires on its final permitted sample, raising fault 9. Reset clears faults and a fresh start initializes execution. A cover reaches a grant after a WAIT timeout and relaunch.

This engine proof uses a 256-word length, symbolic instructions and handshakes, no programming during execution, no simultaneous codec emission and a fixed legal timing configuration. Boundaries are conditional on continued execution without override. It makes no promise of eventual credit, autonomous rearming or an elapsed wall-clock bound while paused.

## Reproduce

From the four-engine checkout with [these tool versions](versions.log), run the following commands. A new run writes to a fresh `build/priority3/run.*` directory. Existing archives are never used as output.

```sh
python3 verification/priority3/results.py
sh verification/priority3/run.sh
make test parity mutations lint selftest arty-sim formal competition-formal
python3 verification/bench/freeze.py
```

Two local runs using the same tools produced [byte-identical CSVs](reproduction.log). The second used a clean checkout of the staged test inputs. The duplicate recheck.csv matches [mutants-timers.csv](../mutants-timers.csv) and is retained only in the local build. This is a reproducibility check by the same developer. The baseline transcript omits C++ compiler invocations and normalizes local paths.

The [baseline](baseline.log) passed 13/13 tests in each simulator, five trace comparisons, nine earlier negative controls and 24 base, induction and cover checks across eight existing groups. The additional timeout group passed separately.

The first command recounts the saved reports. The second recomputes mutations and proofs. The third is the [baseline check](baseline.log) and also needs cocotb, a C++ compiler and Verilator in a path without spaces. The last command checks the original physical archive on the workstation. See the [freeze log](freeze.log). No new physical sign-off was run.
