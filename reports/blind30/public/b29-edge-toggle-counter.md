# b29-edge-toggle-counter — Five-slot presence-pulse gate (all 5 active-low slots required)

- **Category:** `F-NovelFraming`
- **Frozen target:** Interval Omega commit `554737d` (zero RTL edits)
- **Scoring:** `verification/bench/challenge.py` (exact bounded transitions, end released `(0,0)`, no IRQ/UO1-7, final status `0x10`)
- **Sealed hidden vectors SHA-256:** `7561f0d7864cb7dc4ad53967ce7823e0ffffeb20f9f85c5a78e6547bd6ca177e`

## Specification

Input pin P4 idles HIGH (16). After a leading falling-edge sync pulse (20 clocks LOW, 20 clocks HIGH), P4 presents 4 fixed 40-clock slots spaced 40 clocks apart. Each slot begins at `t_sync_rise + 20 + 40*k` (`k = 0..3`): a present pulse drives P4 LOW during the first 20 clocks of the slot (HIGH for the second 20 clocks); a missing pulse stays HIGH.
Output pin P2 (push-pull).
Contract:
- Check that the leading pulse occurred AND all 4 subsequent slots sample LOW at their slot centers (5 total pulses).
- If ALL 5 pulses are present: emit a 16-clock active-low pulse on P2, release P2, and halt cleanly.
- If ANY of the 4 slots is missing (4 or fewer pulses): stay silent and halt cleanly.
- Tolerance: ±12 clocks.
