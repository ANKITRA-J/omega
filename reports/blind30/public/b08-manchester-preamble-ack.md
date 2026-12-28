# b08-manchester-preamble-ack — Manchester 4-bit command tag matcher (0x9)

- **Category:** `B-FramedSerial`
- **Frozen target:** Interval Omega commit `554737d` (zero RTL edits)
- **Scoring:** `verification/bench/challenge.py` (exact bounded transitions, end released `(0,0)`, no IRQ/UO1-7, final status `0x10`)
- **Sealed hidden vectors SHA-256:** `0eda3c57abe39d2e12c09b4de582d660ab1b0dfee712931d26a96efd8d5fd5df`

## Specification

Input pin P4 idles LOW (0). Encoding: bit period = 80 clocks (half-bit = 40 clocks).
- Bit 1 = HIGH (first 40 clk), then LOW (second 40 clk).
- Bit 0 = LOW (first 40 clk), then HIGH (second 40 clk).
Frame = 1 sync bit (`1`), immediately followed by 4 command bits MSB-first.
Output pin P2 (push-pull).
Contract:
- Check BOTH half-bits of every bit (sync + 4 command bits).
- Emit a 16-clock active-high pulse on P2 (then release `pin 2 z`) ONLY for valid Manchester frame with command == `0x9` (binary `1001`).
- Reject all other tags and invalid Manchester violations. Tolerance: ±8 clocks.
