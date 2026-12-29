# Deterministic binary feed-to-order micro-benchmark

This experiment exercises the frozen core at `554737d` with zero RTL edits in pin-level Verilator simulation (`verification/bench/chip.cpp`) at a nominal 60 MHz clock. An agent helped write the four-engine firmware, independent peer checker and plotting script. Results are recorded separately from the physical Arty A7-35T totals.

![Response latency histogram at 60 MHz in RTL simulation](latency.svg)

## Setup

Four programs run concurrently across E0–E3 with a CRC-16/CCITT-FALSE codec (`0x1021`, initial `0xffff`):

| Engine | Words | Role |
|---|---:|---|
| E0 | 82 | Parses 7-byte big-endian quotes on `P4`/`P5`, tracks expected sequence numbers, and forwards bytes plus a local sequence verdict on Q1 |
| E1 | 106 | Validates CRC-16, message type `0x51`, side (`0` or `1`), price collar `128..191` (qualifying `128..159`), and `size + 1 <= 16`; queues qualifying order (`0xa1`) or cancel (`0xc1`) replies on Q2 |
| E2 | 22 | Drives the 2-byte response on `P3` at 5 clocks per bit (80 clocks total) |
| E3 | 6 | Waits for a diagnostic trigger halfway through the burst, then executes `pin 3 low` on `P3` (owned by E2) in the fault run or `nop` in the control run |

Pin ownership assigns `P0` and `P2` to E0, `P1` to E1 and `P3` to E2. Both runs process the same `5,120` synthetic quotes (`seed 0x51a7`, `512` each of 10 balanced classes: `cancel`, `crc`, `duplicate`, `gap`, `order`, `price`, `quiet`, `side`, `size`, `type`) over `13,763,200` compared cycles. The stimulus SHA-256 is `f6bfb426d056651e7acccd1252fbda28b30022f903c6e64445b48a7af8a4e595`.

## Recorded results

See [summary.log](summary.log), [latency.csv](latency.csv) and [quotes.csv](quotes.csv).

| Metric | Result |
|---|---|
| Qualifying responses | `1,024` matched, `0` false, `0` dropped, `0` wrong |
| Last strobe to first reply bit | `min = p50 = p99 = p99.9 = max = 305` clocks (`5,083.333 ns`), jitter `0` clocks (`0.000 ns`) |
| First strobe to first reply bit | `min = p50 = p99 = p99.9 = max = 2,945` clocks (`49,083.333 ns`), jitter `0` clocks (`0.000 ns`) |
| Control vs fault run | Control status `0x97`, fault status `0x100000d7`, first IRQ at cycle `6,897,733` (inside an active reply), trace `0x1c1002ea` (cause 1, E3, PC 4, elapsed 2, pads `0xea`) |
| Paired comparison | `0` drive/enable differences across `13,763,200` cycles, `0` clock latency delta; only `uo[1]` (fault IRQ) differed |
| Independent peer negative controls | `4/4` rejected (`unsolicited`, `missing`, `payload`, `glitch`) |

## Reproduction

Run from the repository root with Python 3.11+, Verilator 5.054+ and assertions enabled:

```sh
sh verification/bench/build.sh
python3 reports/feed_bench/run.py
diff -u reports/feed_bench/summary.log build/feed_bench/summary.log
shasum -a 256 -c reports/feed_bench/evidence.sha256
```

## Scope and limitations

This is a synthetic, fixed-width 7-byte digital protocol evaluated in Verilator RTL simulation. It is not a real exchange feed, market-data stack, NIC, FPGA capture or fabricated ASIC measurement. The peer injects no timing jitter and reads an aligned digital clock/data pair.
