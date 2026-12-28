# b28-morse-sos-check — Morse-style 3-dot + 3-dash detector

- **Category:** `F-NovelFraming`
- **Frozen target:** Interval Omega commit `554737d` (zero RTL edits)
- **Scoring:** `verification/bench/challenge.py` (exact bounded transitions, end released `(0,0)`, no IRQ/UO1-7, final status `0x10`)
- **Sealed hidden vectors SHA-256:** `d837cfd0080e570aff24640856adb5fc2c77335219bb70660febb9dc47166cd4`

## Specification

Input pin P4 idles HIGH (16) and delivers 6 active-low pulses separated by 24-clock HIGH gaps.
- Dot (short): 20 <= W <= 40 clocks
- Dash (long): 60 <= W <= 100 clocks
Output pin P2 (push-pull).
Contract:
- Emit a 30-clock active-low pulse on P2 ONLY for exact pattern `dot, dot, dot, dash, dash, dash`.
- Reject any wrong width or count silently. Tolerance: ±8 clocks.
