# b15-multi-reg-mux — 2-bit command register selector (0x3C / 0xC3)

- **Category:** `C-Bidirectional`
- **Frozen target:** Interval Omega commit `554737d` (zero RTL edits)
- **Scoring:** `verification/bench/challenge.py` (exact bounded transitions, end released `(0,0)`, no IRQ/UO1-7, final status `0x10`)
- **Sealed hidden vectors SHA-256:** `be24c60e3bbfcc07b24e574f58673c044ce01c710fe749fc504696e29bcc18ac`

## Specification

Inputs: P5 = strobe clock (idles LOW), P4 = cmd bit (MSB first, 2 bits).
Outputs: P0 = data (pp), P1 = clk (pp). Both released at end.
Contract:
- Sample 2 bits MSB-first on P4 on rising edges of P5:
  - `01` -> send `0x3C` LSB-first on P0 (clocked by P1: 6 setup, 10 high, 10 low).
  - `10` -> send `0xC3` LSB-first on P0 (same clock).
  - `00` or `11` -> stay silent on P0/P1 and halt cleanly.
- Tolerance: ±8 clocks.
