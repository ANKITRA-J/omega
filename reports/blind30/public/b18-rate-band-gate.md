# b18-rate-band-gate — Baud-band lock gate (accept 60..140 clocks)

- **Category:** `D-AdaptiveTiming`
- **Frozen target:** Interval Omega commit `554737d` (zero RTL edits)
- **Scoring:** `verification/bench/challenge.py` (exact bounded transitions, end released `(0,0)`, no IRQ/UO1-7, final status `0x10`)
- **Sealed hidden vectors SHA-256:** `19f9caee676507da0dcf0103df02c682cca9f21971b20652629a6ae944fe972c`

## Specification

Input pin P4 idles HIGH (16) and delivers one active-low pulse of width T.
Output pin P2 (push-pull).
Contract:
- Emit a 20-clock active-low pulse on P2 ONLY when 60 <= T <= 140.
- Reject T = 40, 59, 141, 180 silently. Tolerance: ±8 clocks.
