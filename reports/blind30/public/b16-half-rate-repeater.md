# b16-half-rate-repeater — Adaptive half-period pulse repeater

- **Category:** `D-AdaptiveTiming`
- **Frozen target:** Interval Omega commit `554737d` (zero RTL edits)
- **Scoring:** `verification/bench/challenge.py` (exact bounded transitions, end released `(0,0)`, no IRQ/UO1-7, final status `0x10`)
- **Sealed hidden vectors SHA-256:** `f7e042fbe3b4c753f55d0b0942e93aa062117220d61392210a3d11d679c9884e`

## Specification

Input pin P4 idles HIGH (16) and delivers one active-low sync pulse of duration T clocks (tested across T = 64, 100, 160, 240).
Output pin P2 (push-pull). Bounds config: P in [16, 200].
Contract:
- Measure T, set P = floor(T / 2) (`adapt 1`), then emit one active-low pulse on P2 of duration P clocks (using `anchor`, `pin 2 low`, `tick p`, `pin 2 z`).
- Tolerance: ±8 clocks.
