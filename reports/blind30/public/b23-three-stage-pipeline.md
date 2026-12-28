# b23-three-stage-pipeline — Three-engine RX -> invert -> TX pipeline

- **Category:** `E-MultiEngine`
- **Frozen target:** Interval Omega commit `554737d` (zero RTL edits)
- **Scoring:** `verification/bench/challenge.py` (exact bounded transitions, end released `(0,0)`, no IRQ/UO1-7, final status `0x10`)
- **Sealed hidden vectors SHA-256:** `cb8fe5221c7d25ad3499b0f9e7da1f3fabb71954f3e1bd3316fccaa31ffd2466`

## Specification

Input pin P4 idles HIGH (16), delivering one 8N1 byte at 64 clocks/bit.
Engines: E0 reads P4 -> queue -> E1 bitwise-inverts (`~byte`) -> queue -> E2 owns P2 (pp) and transmits inverted 8N1 frame at 64 clocks/bit (then `pin 2 z`).
Tolerance: ±10 clocks.
