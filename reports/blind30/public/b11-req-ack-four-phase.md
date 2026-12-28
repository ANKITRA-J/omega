# b11-req-ack-four-phase — Three-transaction 4-phase REQ/ACK responder

- **Category:** `C-Bidirectional`
- **Frozen target:** Interval Omega commit `554737d` (zero RTL edits)
- **Scoring:** `verification/bench/challenge.py` (exact bounded transitions, end released `(0,0)`, no IRQ/UO1-7, final status `0x10`)
- **Sealed hidden vectors SHA-256:** `5602eafdb4912ce2879e7228ed5f644aae7f17fb211469cda492e4f71bc48507`

## Specification

Input REQ on P4 (idles LOW = 0). Output ACK on P2 (push-pull, released after 3rd transaction finishes).
Contract:
- Repeat exactly 3 times:
  1. Wait for P4 == HIGH.
  2. Drive P2 HIGH.
  3. Wait for P4 == LOW.
  4. Drive P2 LOW.
- After the 3rd ACK drops LOW, release P2 (`pin 2 z`). Tolerance: ±8 clocks.
