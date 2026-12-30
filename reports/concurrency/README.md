# When does a second program change an edge?

**RTL simulation, nominal 60 MHz, 2026-12-30.** I compared E0's P0 clock with a single-engine recording. In 416 comparisons, all 553,553 edges and 5,111,808 samples matched exactly. **The other 32 comparisons all shifted.** In those cases E0 had to enqueue a token before raising P0 and a second writer competed for the same destination. Its low time stretched by up to eight clocks (133.3 ns). The guard does not reserve queue bandwidth.

## Measurements

I captured 12,288 consecutive clocks per run, starting immediately after the RUN frame. I used four programmed half-periods and eight initial phases for each of 15 profiles. Each profile has 32 records. The 480 captures include 32 baselines. All 480 met their checks, including the expected contention and exception cases. I counted repeated runs only once.

| P0 half-period | Baseline and matching profiles, min / p50 / max | Jitter | Competing writer, min / p50 / max | Jitter | Largest cumulative edge lag |
|---:|---:|---:|---:|---:|---:|
| 5 | 5 / 5 / 5 | 0 | 5 / 5 / 13 | 8 | 5,440 |
| 8 | 8 / 8 / 8 | 0 | 8 / 8 / 16 | 8 | 1,366 |
| 13 | 13 / 13 / 13 | 0 | 13 / 13 / 21 | 8 | 460 |
| 31 | 31 / 31 / 31 | 0 | 31 / 31 / 39 | 8 | 201 |

All times are core clocks. I measured complete intervals between successive transitions, pooling all eight phases for each row. Jitter is maximum minus minimum. Edge lag compares equal transition numbers from the same time origin, without phase alignment. Repeated delays accumulate. For example, at half-period 5, phase 0, only 1,364 of the baseline's 2,452 transitions fit. The largest lag of 5,440 clocks is cumulative, while the largest single interval grew by eight. [Each row](matrix.csv) gives the lag distribution, edge count change and differing samples over the entire fixed window, including any unmatched tail.

## Workloads and controls

| Profiles | Activity | E0 result |
|---|---|---|
| `solo`, `two`, `three`, `four` | One to four independent pin loops at different rates | Same first transition at sample 30 + phase, identical later transitions |
| `dual`, `queue`, `mixed` | Four engines. Both Manchester codecs active, two writers feeding E3, or both loads together | No shift. E3 exposed the alternating token bits on P3 every 17 clocks in the queue tests |
| `solo_host`, `mixed_host`, `mixed_trace` | Repeated 48-bit SPI reads on one or four engines, recording or frozen | No shift during register reads, denied trace requests or successful trace reads |
| `third_codec` | E1 and E2 own the two codecs. E3 tries an unassigned command after 512 clocks | E3 stopped with exception 8. E0–E2 continued with zero P0 shift |
| `owner_solo`, `owner_dual` | E0 replaces a NOP with a CRC step. In the four-engine case E1 sends Manchester and E2 feeds E3 | P0 matched the solo baseline. E0 CRC readbacks matched the single-owner run |
| `put_alone`, `put_contended` | E0 replaces the NOP with PUT to E1. E1 consumes every nine clocks. Only the second run adds E2 sending to E1 | No shift with E0 alone writing. The same E0 binary stalled with the competing writer |

**Codec allocation.** The [loader](../../src/project.v) assigns each block to one engine for a sealed image. There is no run-time contest for a shared codec slot. I tested simultaneous use of both blocks, an unassigned requester and a duplicate assignment. Assigning both blocks to E0 failed SEAL with status `0x20` and left the pins idle. I also delayed one captured edge in memory by one clock. The comparator found the exact one-clock error. See [run.log](run.log).

**Host activity.** I sampled P0 drive and enable on every clock, including all SPI bit times. The host started four clocks later per phase step. Each host profile issued 20 requests per capture with a NOP after each request. [MISO replies](reads.csv) include 1,152 register reads, 512 unavailable TRACE replies (`0xffffffff`) during recording and 256 successful reads of the first frozen word (`0xfc000000`). A policy match on low P7 froze just the recorder, raised the expected IRQ and kept all four lanes running. This tests repeated access to one known word. It does not demonstrate simultaneous recording and trace SRAM readout.

## Reproduction

I ran the scripts with a clean export of `a3eaee5293ce1ac10f2420306d2d2dab61ababb4`, core `554737d`, Verilator 5.055 devel `v5.054-354-g005ee501b (mod)`, Apple clang 21.0.0 and Python 3.11.18 on arm64. Python 3.9.6 reproduced all five output files byte for byte. The [build](build.sh) appends a [sampler](observe.cpp) to a temporary copy of the [pin driver](../../verification/bench/chip.cpp). It uses behavioral SRAM with the existing `--no-timing` setting and two ignored startup `#0` delays. I accessed only public ASIC ports.

From the repository root, the [offline checker](check.py) expands the 64 distinct [waveforms](waves.csv), verifies their hashes and recalculates the distributions against the expected P0 schedule. Each hex field packs samples MSB first. The digest covers one byte per sample, 0 or 1. The simulation separately checks output enable throughout. The matrix records only the selected CRC readbacks and end-of-run status and FIFO snapshots.

```sh
shasum -a 256 -c reports/concurrency/evidence.sha256
python3 reports/concurrency/check.py
```

For the full [simulation](run.py), run the following with Python assertions enabled.

```sh
set -e
sh reports/concurrency/build.sh
d=build/concurrency
python3 reports/concurrency/run.py > "$d/run.log"
python3 reports/concurrency/check.py "$d" > "$d/summary.log"
for f in run.log summary.log waves.csv matrix.csv reads.csv; do
  cmp "$d/$f" "reports/concurrency/$f"
done
```

This finite matrix measures one healthy lane with specified firmware and loads. It gives no bound for arbitrary traffic, shared destinations or analog timing. It adds no FPGA, gate-level or silicon measurements. An agent helped implement and check this experiment. See [AI use](../../AI_USE.md).
