# b25-split-tx-rx-echo — Back-to-back 2-byte pipelined inverted UART echo

- **Category:** `E-MultiEngine`
- **Frozen target:** Interval Omega commit `554737d` (zero RTL edits)
- **Scoring:** `verification/bench/challenge.py` (exact bounded transitions, end released `(0,0)`, no IRQ/UO1-7, final status `0x10`)
- **Sealed hidden vectors SHA-256:** `668c6767446a6d9830ccc798237e824ec3a58dbf25486dcf61ee27b800f88845`

## Specification

Input pin P4 idles HIGH (16) and delivers two consecutive 8N1 bytes at 64 clocks/bit (separated by >= 128 idle high clocks).
Engines: E0 receives each byte on P4 and queues it to E1. E1 owns P2 (pp), bitwise-inverts each byte (`~byte`), and transmits it as an 8N1 frame on P2 at 64 clocks/bit (releasing P2 after the 2nd stop bit).
Tolerance: ±12 clocks.
