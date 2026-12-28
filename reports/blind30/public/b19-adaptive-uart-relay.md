# b19-adaptive-uart-relay — 0x55-trained adaptive 1-byte UART relay

- **Category:** `D-AdaptiveTiming`
- **Frozen target:** Interval Omega commit `554737d` (zero RTL edits)
- **Scoring:** `verification/bench/challenge.py` (exact bounded transitions, end released `(0,0)`, no IRQ/UO1-7, final status `0x10`)
- **Sealed hidden vectors SHA-256:** `f13f3336990e508366c46c3b2ef5091ddeb0fb4a609d7ad2fe8c35a1e6a672ff`

## Specification

Input pin P4 idles HIGH (16). It sends a training byte `0x55` (10 bits at period T), one idle high bit (1*T), and one 8N1 data byte B at the same period T (tested at T = 64, 100, 160).
Output pin P2 (push-pull). Bounds config: P in [40, 220].
Contract:
- Train P from the first low pulse of `0x55` (`adapt 0`), skip the remaining training edges, receive byte B LSB-first at period P, then immediately transmit B (unmodified 8N1, LSB-first) on P2 at period P and release `pin 2 z`.
- Tolerance: ±10 clocks on edges (covers adaptive integer rounding across rates).
