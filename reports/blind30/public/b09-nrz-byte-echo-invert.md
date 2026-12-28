# b09-nrz-byte-echo-invert — 8N1 bitwise-inverted byte echo (80 clk/bit)

- **Category:** `B-FramedSerial`
- **Frozen target:** Interval Omega commit `554737d` (zero RTL edits)
- **Scoring:** `verification/bench/challenge.py` (exact bounded transitions, end released `(0,0)`, no IRQ/UO1-7, final status `0x10`)
- **Sealed hidden vectors SHA-256:** `c7b707b83f276ab2bab7eb5af893a9dbb5dc176938c8ceff8f263319a9ee4224`

## Specification

Input pin P4 idles HIGH (16). Standard 8N1 UART frame (start 0, 8 data LSB-first, stop 1) at EXACTLY 80 clocks/bit.
Output pin P2 (push-pull, released after stop bit).
Contract:
- If stop bit == 0: do NOT transmit on P2 and halt.
- If stop bit == 1: transmit an 8N1 frame on P2 containing the bitwise complement (`~byte & 0xFF`), LSB-first, at 80 clocks/bit (start 0, 8 data bits, stop 1, then release `pin 2 z`).
- Tolerance: ±8 clocks on TX edge start; relative bit width within ±2 clocks.
