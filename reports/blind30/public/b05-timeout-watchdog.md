# b05-timeout-watchdog — Stuck-low open-drain alert watchdog

- **Category:** `A-PulseClassifier`
- **Frozen target:** Interval Omega commit `554737d` (zero RTL edits)
- **Scoring:** `verification/bench/challenge.py` (exact bounded transitions, end released `(0,0)`, no IRQ/UO1-7, final status `0x10`)
- **Sealed hidden vectors SHA-256:** `7edcb45cbf0fa3c690ecc0b51db94002a3abd693105fbc71897424306235e911`

## Specification

Input pin P4 idles HIGH (16) and drops LOW.
Output pin P3 is configured as open-drain (owner E0, max_low=64).
Contract:
- After P4 falls LOW, inspect P4 at t_fall + 200 clocks.
- If P4 has already returned HIGH by t_fall + 200: keep P3 silent and halt cleanly.
- If P4 is still LOW at t_fall + 200: emit a 16-clock open-drain LOW alert pulse on P3, release P3, and halt cleanly without asserting IRQ.
- Tolerance: ±12 clocks on response timing.
