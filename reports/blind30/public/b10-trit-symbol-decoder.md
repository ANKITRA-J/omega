# b10-trit-symbol-decoder — Four-symbol ternary pulse decoder (0-2-1-0)

- **Category:** `B-FramedSerial`
- **Frozen target:** Interval Omega commit `554737d` (zero RTL edits)
- **Scoring:** `verification/bench/challenge.py` (exact bounded transitions, end released `(0,0)`, no IRQ/UO1-7, final status `0x10`)
- **Sealed hidden vectors SHA-256:** `83d4b6d93e93d4b556a76a1c8e75491d19c6845364fe34b75aeb3e45d1f1c4f2`

## Specification

Input pin P4 idles HIGH (16) and delivers 4 active-low pulses separated by 24-clock HIGH gaps.
Symbol widths:
- `0`: W < 40 clocks
- `1`: 40 <= W < 76 clocks
- `2`: 76 <= W < 120 clocks
- `error`: W >= 120 clocks
Output pin P2 (push-pull).
Contract:
- Emit a 12-clock active-low pulse on P2 (then release) ONLY for the exact 4-symbol sequence `0, 2, 1, 0`.
- Reject all other sequences and any `error` symbol. Tolerance: ±8 clocks.
