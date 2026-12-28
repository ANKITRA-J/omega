# b26-key-sequence-lock — Three-pulse knock-code unlock detector

- **Category:** `F-NovelFraming`
- **Frozen target:** Interval Omega commit `554737d` (zero RTL edits)
- **Scoring:** `verification/bench/challenge.py` (exact bounded transitions, end released `(0,0)`, no IRQ/UO1-7, final status `0x10`)
- **Sealed hidden vectors SHA-256:** `14c95c97b4baa23a6850781a0c007cc320daed44dce9f9a57ebab28aecb27f03`

## Specification

Input pin P4 idles HIGH (16) and delivers 3 active-low pulses separated by 2 HIGH gaps: (W1, G1, W2, G2, W3).
Output pin P2 (push-pull).
Contract:
- Emit a 20-clock active-low unlock pulse on P2 ONLY when ALL hold:
  - 40 <= W1 <= 60
  - 20 <= G1 <= 40
  - 40 <= W2 <= 60
  - W3 >= 100
  (G2 may be any duration.)
- Reject every mismatch silently. Tolerance: ±8 clocks.
