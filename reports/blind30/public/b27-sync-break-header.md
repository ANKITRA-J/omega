# b27-sync-break-header — Sync-break (>=150 clk) delimited 8N1 header matcher (0xE7)

- **Category:** `F-NovelFraming`
- **Frozen target:** Interval Omega commit `554737d` (zero RTL edits)
- **Scoring:** `verification/bench/challenge.py` (exact bounded transitions, end released `(0,0)`, no IRQ/UO1-7, final status `0x10`)
- **Sealed hidden vectors SHA-256:** `75962692fbe75e10a09905776686be2f8bcd0c55ebe2d8753658ec5f48156755`

## Specification

Input pin P4 idles HIGH (16). It may emit one short distraction low pulse (<120 clk) before a sync break (low >= 150 clk), followed by a HIGH gap and one 8N1 frame at 64 clocks/bit.
Output pin P2 (push-pull).
Contract:
- Ignore low pulses shorter than 150 clocks while waiting for the break.
- After the break (>= 150 clk low) ends, read the next 8N1 frame (64 clk/bit, LSB-first).
- Emit a 16-clock active-low pulse on P2 ONLY if data == `0xE7` and stop == `1`. Tolerance: ±8 clocks.
