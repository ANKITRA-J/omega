# b30-crc-assisted-frame — 4-bit opcode (0xD) + even-parity + stop gate

- **Category:** `F-NovelFraming`
- **Frozen target:** Interval Omega commit `554737d` (zero RTL edits)
- **Scoring:** `verification/bench/challenge.py` (exact bounded transitions, end released `(0,0)`, no IRQ/UO1-7, final status `0x10`)
- **Sealed hidden vectors SHA-256:** `a67dcaf172d2fd2090c7e5dd1a38c0df4125d0e4489da094cb124d2cd29f6706`

## Specification

Input pin P4 idles HIGH (16). Frame format at 48 clocks/bit:
start (0), 4 opcode bits LSB-first, 1 even-parity bit (total 1s across 4 opcode + parity is even), 1 stop bit (1).
Output pin P2 (push-pull).
Contract:
- Emit a 14-clock active-low pulse on P2 ONLY when start==0, opcode==`0xD` (LSB-first: 1,0,1,1), parity==`1`, and stop==`1`.
- Reject wrong opcode, bad parity, and bad stop bit silently. Tolerance: ±8 clocks.
