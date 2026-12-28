# b17-double-rate-echo — Adaptive matched-period square burst

- **Category:** `D-AdaptiveTiming`
- **Frozen target:** Interval Omega commit `554737d` (zero RTL edits)
- **Scoring:** `verification/bench/challenge.py` (exact bounded transitions, end released `(0,0)`, no IRQ/UO1-7, final status `0x10`)
- **Sealed hidden vectors SHA-256:** `78237f7aabf89bb908f4b2e267057aee618ec902ec302cf141fca6b1d0b10c95`

## Specification

Input pin P4 idles HIGH (16) and delivers one active-low training pulse of duration T (tested at T = 50, 90, 140).
Output pin P2 (push-pull). Bounds config: P in [20, 250].
Contract:
- Measure T (`adapt 0`), then emit 4 alternating intervals (LOW, HIGH, LOW, HIGH) on P2, each lasting P clocks (then `pin 2 z`).
- Tolerance: ±8 clocks.
