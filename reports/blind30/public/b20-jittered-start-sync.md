# b20-jittered-start-sync — Resynchronizing 3-pulse responder (varying gaps)

- **Category:** `D-AdaptiveTiming`
- **Frozen target:** Interval Omega commit `554737d` (zero RTL edits)
- **Scoring:** `verification/bench/challenge.py` (exact bounded transitions, end released `(0,0)`, no IRQ/UO1-7, final status `0x10`)
- **Sealed hidden vectors SHA-256:** `d27a4149982cf97adb8daa9fe1488e25b7d9aedb3218df40bf910f18d647b608`

## Specification

Input pin P4 idles HIGH (16) and delivers 3 active-low pulses (20 clocks each) separated by irregular HIGH gaps.
Output pin P2 (push-pull, released after 3rd reply).
Contract:
- On EACH of the 3 falling edges, emit a 12-clock active-low pulse on P2, drive/release P2 cleanly back to idle (`pin 2 z` after each pulse), and wait for P4 HIGH before waiting for the next falling edge.
- Tolerance: ±8 clocks.
