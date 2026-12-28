# b02-double-glitch-reject — Double-pulse glitch rejector

- **Category:** `A-PulseClassifier`
- **Frozen target:** Interval Omega commit `554737d` (zero RTL edits)
- **Scoring:** `verification/bench/challenge.py` (exact bounded transitions, end released `(0,0)`, no IRQ/UO1-7, final status `0x10`)
- **Sealed hidden vectors SHA-256:** `1ad6d9fec266f193b4f2a28d805364efb9a93a66441a4fc052b946197fda1ecb`

## Specification

Input pin P4 idles HIGH (16). It delivers two active-low pulses separated by one HIGH gap: (W1 low, G high, W2 low), then returns HIGH.
Output pin P2 (push-pull).
Contract:
- Emit one active-low 12-clock pulse on P2 (then release) ONLY when W1 >= 48, G <= 40, and W2 >= 48.
- Otherwise stay silent and halt cleanly.
- Tolerance: ±8 clocks from a clean single-lane Omega response.
