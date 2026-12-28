# b04-duty-alarm — Asymmetric duty alarm (low >= 96 and high <= 48)

- **Category:** `A-PulseClassifier`
- **Frozen target:** Interval Omega commit `554737d` (zero RTL edits)
- **Scoring:** `verification/bench/challenge.py` (exact bounded transitions, end released `(0,0)`, no IRQ/UO1-7, final status `0x10`)
- **Sealed hidden vectors SHA-256:** `35df366004d1da407ef19fe4253d05904925a516ffd02b56e5d0e9e7402c06d6`

## Specification

Input pin P4 idles HIGH (16), drops LOW for L clocks, rises HIGH for H clocks, then falls LOW again (ending after 16 clocks).
Output pin P2 (push-pull).
Contract:
- Emit one 14-clock active-low pulse on P2 (then release) ONLY if L >= 96 AND H <= 48.
- Otherwise remain silent and halt cleanly. Tolerance: ±8 clocks.
