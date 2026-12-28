# b03-three-level-reply — Three-band low-pulse encoder (1/2/3 reply pulses)

- **Category:** `A-PulseClassifier`
- **Frozen target:** Interval Omega commit `554737d` (zero RTL edits)
- **Scoring:** `verification/bench/challenge.py` (exact bounded transitions, end released `(0,0)`, no IRQ/UO1-7, final status `0x10`)
- **Sealed hidden vectors SHA-256:** `22906430136db1f4d3a686202335471c8e615ae4eaec6702e24cbf8c94421585`

## Specification

Input pin P4 idles HIGH (16) and delivers one active-low pulse of width W.
Output pin P2 (push-pull).
Contract:
- If W < 40: emit 1 low pulse on P2 (8 low, release).
- If 40 <= W < 100: emit 2 low pulses on P2 (8 low, 8 high, 8 low, release).
- If W >= 100: emit 3 low pulses on P2 (8 low, 8 high, 8 low, 8 high, 8 low, release).
- Note: high intervals between pulses drive P2 HIGH actively before final release (`pin 2 z`). Tolerance: ±8 clocks.
