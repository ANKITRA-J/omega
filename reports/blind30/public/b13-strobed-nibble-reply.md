# b13-strobed-nibble-reply — CS-gated 4-bit LSB-in, MSB-out clocked reply

- **Category:** `C-Bidirectional`
- **Frozen target:** Interval Omega commit `554737d` (zero RTL edits)
- **Scoring:** `verification/bench/challenge.py` (exact bounded transitions, end released `(0,0)`, no IRQ/UO1-7, final status `0x10`)
- **Sealed hidden vectors SHA-256:** `d22421fbfed87499e9ab8493cf0caa9b88571d6952cce089cd58b9006fc68897`

## Specification

Inputs: P6 = active-low CS (idles HIGH = 64), P5 = SCLK (idles LOW), P4 = DATA_IN.
Outputs: P2 = DATA_OUT (push-pull), P1 = CLK_OUT (push-pull). Both released after reply.
Contract:
- Wait for P6 LOW, then sample 4 bits LSB-first from P4 on 4 rising edges of P5.
- Wait for P6 HIGH.
- Shift those 4 bits out on P2 **MSB-first** (reverse order relative to receipt; the last bit received shifts out first).
- Clock each bit on P1: drive P2, wait 8 clocks, raise P1 for 12 clocks, lower P1 for 12 clocks. Release P2 and P1 after the 4th bit. Tolerance: ±16 clocks.
