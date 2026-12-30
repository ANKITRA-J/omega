# Six guard veto causes during UART to SPI transfers

**RTL simulation at a nominal 60 MHz, 2026-12-30.** I compared 6,000 faulty runs with 6,000 matched controls. All 6,000 pairs passed. I found **zero disturbed SPI transfers out of 24,000 paired transfers** and zero healthy output differences over 72,764,339 compared clocks. This experiment uses behavioral SRAM. It adds no FPGA, gate-level or silicon results.

## Coverage gap in the earlier campaign

I checked the [original generator](../../verification/bench/containment.py), its [recount](../../verification/bench/audit_results.py) and the four archived logs starting at [0](../competition/containment-0.log), [2500](../competition/containment-2500.log), [5000](../competition/containment-5000.log) and [7500](../competition/containment-7500.log). Each log reports 500 pairs per cause for codes 1–5. The generator chooses from five variants and never enables a policy row. The 10,000 archived pairs therefore contain 2,000 per cause for 1–5 and **zero policy aborts**. The logs report 120,871,301 compared clocks and 8,000 / 2,000 IRQs at 9 / 12 clocks from the trigger. I recounted those summaries without rerunning that campaign.

The [formal edge proof](../../formal/bounds/) and [simulated bring-up test](../tt_bringup/) already cover cause 6 separately. The new experiment tests it during an active transfer.

## New simulation results

Latency counts clocks from the first high P7 stimulus sample to the first high fault IRQ sample. Each value includes input synchronization and the E3 instruction sequence. The median averages the middle two samples. The last column counts transfers with any healthy output difference, including during the idle tail.

| Cause | Fault injected on E3 | Pairs passed | Trigger to IRQ in clocks, min / median / max | Disturbed |
|---|---|---:|---:|---:|
| 1 · Ownership | Drive P0 owned by E1 | 1,000/1,000 | 4 / 10 / 17 | 0/4,000 |
| 2 · Open drain | Request active high on P2 | 1,000/1,000 | 4 / 10 / 17 | 0/4,000 |
| 3 · Low limit | Leave P2 low at the release deadline | 1,000/1,000 | 4 / 11 / 17 | 0/4,000 |
| 4 · Minimum width | Release P2 one clock early | 1,000/1,000 | 4 / 11 / 17 | 0/4,000 |
| 5 · Turnaround | Re-enable P2 one clock early | 1,000/1,000 | 5 / 18 / 31 | 0/4,000 |
| 6 · Policy | Drive P2 low while P5 and P7 are high | 1,000/1,000 | 5 / 11.5 / 18 | 0/4,000 |

**Release timing.** E3 holds P5 high before each trigger. Its output enable fell on the first IRQ sample in all 6,000 probes. P2 was also released at that sample, including cause 5 where it was already idle. I checked that both stayed released for the rest of the capture. This observation is distinct from the [one-transition guard property](../../formal/bounds/edge.sv).

**Policy timing.** A [policy row](../../src/guard.v) observes registered drives. In all 1,000 policy probes P2 drove low for **one clock** before the abort. For example, [pair 5](windows.csv) shows the P7 trigger at 3,188, P2 enabled low at 3,200, then IRQ and release at 3,201. The trace reports PC 4, the instruction after the drive at PC 3. Clearing just the E3 abort mask in a separate simulation removed the IRQ and extended the low pulse to two clocks. For a transition that must never reach a pin, the policy monitor alone is insufficient.

## Method and limits

- I loaded the [audit bridge](../../tools/demo.py) through the [48-bit host port](../../verification/bench/chip.cpp). E0 receives trained UART bytes, E1 emits SPI, E2 computes CRC-32 and E3 runs the probe. Only one E3 instruction changes within each pair. Configuration, input, code length and the other engines stay fixed. The loader recomputes its seal.
- Seed `0x6A170000 + index` selects four bytes, four UART periods (48–160 clocks/bit), trigger offset and delays. Each cause targets each byte position 250 times. I checked that the P7 trigger and the IRQ both fall inside the selected SPI transfer in the probe, and inside the matching window in the control. I varied the first delay `n` and turnaround delay `k` from 1 to 14 clocks. Expected trigger latency is `3 + n` for codes 1–4, `3 + n + k` for 5 and `3 + n + 1` for 6.
- I compared post-edge drive and enable signals on P0, P1, P3, P4, P6 and P7 and every dedicated output except IRQ. I checked E3's P2/P5 behavior and IRQ separately. Each side must decode as four SPI bytes with 16 edges per byte, correct payload, enables and half-period. I also checked both CRCs, status and the frozen trace cause, engine and PC. E0–E2 remain running at the status read. The next pair starts with a reset.
- [Per-pair records](pairs.csv) store the index, payload, UART periods in byte order, timing, probe status, trace, CRC, mismatches and failure reason. [Windows](windows.csv) retain six examples. Hex snapshots encode dedicated outputs, enables and drive in descending byte order. The [offline check](check.py) recounts the CSV, checks CRCs with a second method and inspects the saved windows. Only a simulation replay compares every cycle.
- I ran [controls.py](controls.py) and the checker [rejected 7/7](controls.log) deliberately corrupted captures. The separate mask control exercises the RTL. No sweep trials failed. In development, two invocations exited at argument parsing because I registered `--jobs` too late. I fixed that before the passing 30-pair pilot and full run. Pilot and control runs do not contribute to the table.

This result applies to one bridge with a dedicated injector and trusted configuration. It does not establish isolation under competing queue writers, simultaneous faults, a policy targeting several engines, or electrical contention. An agent assisted with the scripts and review. See [AI use](../../AI_USE.md).

## Reproduction

I built from a clean export of `4391680551ba860d12ad8ef5c52d4e072f3f403f` with the added scripts here. The frozen core is `554737d548d1ce9f98073ccb86909ce1a8aa3d44`. I used Python 3.11.18, Verilator 5.055 devel `v5.054-354-g005ee501b (mod)` and Apple clang 21.0.0 on arm64. The existing build uses `--no-timing` and reports two ignored SRAM startup `#0` delays. I also reproduced 48 pairs (indices 4788–4835), the controls, windows and recount byte for byte with Python 3.9.6.

Run from the repository root with assertions enabled. The first block needs no simulator.

```sh
git diff --exit-code 554737d -- src spec reports/final-checks.json
shasum -a 256 -c reports/competition/evidence.sha256
shasum -a 256 -c reports/veto6/evidence.sha256
python3 verification/bench/audit_results.py
python3 reports/veto6/check.py
```

For a fresh simulation with [run.py](run.py), use a clean checkout. Generated files stay under `build/`.

```sh
set -e
sh verification/bench/build.sh
mkdir -p build/veto6
python3 reports/veto6/run.py --count 6000 --jobs 4 > build/veto6/campaign.log
python3 reports/veto6/controls.py > build/veto6/controls.log
python3 reports/veto6/check.py build/veto6/pairs-0-6000.csv > build/veto6/summary.log
cmp reports/veto6/pairs.csv build/veto6/pairs-0-6000.csv
for f in campaign.log controls.log windows.csv summary.log; do
  cmp "reports/veto6/$f" "build/veto6/$f" || exit 1
done
```

For a single policy example, run `python3 reports/veto6/run.py --start 5 --count 1`. I replayed the full sweep after adding an explicit trigger-in-transfer check. I counted each pair once. The [campaign log](campaign.log) reports the outcome and the [summary](summary.log) keeps both cohorts separate.

For the second interpreter check, select Python 3.9.6 as `python3` in the same checkout after the full replay.

```sh
set -e
python3 reports/veto6/run.py --start 4788 --count 48 --jobs 2
sed -n '1p;4790,4837p' reports/veto6/pairs.csv | cmp - build/veto6/pairs-4788-48.csv
python3 reports/veto6/controls.py > build/veto6/replay-controls.log
cmp reports/veto6/controls.log build/veto6/replay-controls.log
cmp reports/veto6/windows.csv build/veto6/windows.csv
python3 reports/veto6/check.py > build/veto6/replay-check.log
cmp reports/veto6/summary.log build/veto6/replay-check.log
```
