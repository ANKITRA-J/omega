# b07-9bit-wakeup — 9-bit multidrop wakeup frame (addr 0xB4)

- **Category:** `B-FramedSerial`
- **Frozen target:** Interval Omega commit `554737d` (zero RTL edits)
- **Scoring:** `verification/bench/challenge.py` (exact bounded transitions, end released `(0,0)`, no IRQ/UO1-7, final status `0x10`)
- **Sealed hidden vectors SHA-256:** `74ba7ea16642a486029037d6d04d7c5f46a8427432f42fbebe88a1de1eae5cac`

## Specification

Input pin P4 idles HIGH (16). Frame format: start(0), 8 data bits LSB-first, 9th wakeup bit (1=address, 0=data), stop(1). Bit period = 64 clocks.
Output pin P2 (push-pull).
Contract:
- Emit a 12-clock active-low wake pulse on P2 ONLY when wakeup==1, stop==1, and data==0xB4 (0b10110100 LSB-first: 0,0,1,0,1,1,0,1).
- Ignore data frames (wake==0), wrong addresses, and framing errors. Tolerance: ±8 clocks.
