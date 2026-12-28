# b06-7e1-odd-ack — 7O1 serial exact-address (0x2A) ACK

- **Category:** `B-FramedSerial`
- **Frozen target:** Interval Omega commit `554737d` (zero RTL edits)
- **Scoring:** `verification/bench/challenge.py` (exact bounded transitions, end released `(0,0)`, no IRQ/UO1-7, final status `0x10`)
- **Sealed hidden vectors SHA-256:** `3d71f8e85aaed9fd0b4c1c7b0fe146a61b505f4929eff0111d970cb91ece2bbe`

## Specification

Input pin P4 idles HIGH (16). Frame format: 1 start bit (0), 7 data bits LSB-first, 1 odd-parity bit (total ones across data+parity is odd), 1 stop bit (1). Bit period = 64 clocks.
Output pin P2 (push-pull).
Contract:
- Sample each bit at mid-bit after detecting start edge.
- Emit a 10-clock active-low ACK pulse on P2 ONLY if start==0, data==0x2A (binary 0101010, odd parity bit == 0), parity==0, and stop==1.
- Reject wrong byte, wrong parity, and bad stop bit (keep P2 silent). Tolerance: ±8 clocks.
