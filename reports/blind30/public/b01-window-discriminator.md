# b01-window-discriminator — Low-pulse window discriminator (30..60 clocks)

- **Category:** `A-PulseClassifier`
- **Frozen target:** Interval Omega commit `554737d` (zero RTL edits)
- **Scoring:** `verification/bench/challenge.py` (exact bounded transitions, end released `(0,0)`, no IRQ/UO1-7, final status `0x10`)
- **Sealed hidden vectors SHA-256:** `3f99222afdff6736c010bab26690e7258ca7dfd290093facf9d7f2a812c19970`

## Specification

Input pin P4 idles HIGH (bitmask 16) and delivers one active-low pulse of width W clocks, then returns HIGH.
Output pin P2 (push-pull, owner E0, released after halt).
Contract:
- If W < 30 or W > 60: keep P2 silent (no edges) and halt cleanly.
- If 30 <= W <= 60: emit one active-low pulse on P2 of length 10 clocks (exact drive-low duration 10, then release), starting within [t_rise+3, t_rise+18], where t_rise is the first clock P4 returns HIGH.
- Use tolerances: each edge window allows exact timing ±8 clocks around a standard single-lane Omega response. No IRQ or UO1-7 activity.
