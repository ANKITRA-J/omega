# b12-open-drain-presence-id — Reset-gated presence pulse + clocked 0xC3 ID

- **Category:** `C-Bidirectional`
- **Frozen target:** Interval Omega commit `554737d` (zero RTL edits)
- **Scoring:** `verification/bench/challenge.py` (exact bounded transitions, end released `(0,0)`, no IRQ/UO1-7, final status `0x10`)
- **Sealed hidden vectors SHA-256:** `86fa71e1e50f88b802f4f7fa96fb845f313beef817aeb1f43a4365ad919a9594`

## Specification

Input P4 = active-low reset (idles HIGH = 16). Input P5 = host shift clock (idles LOW = 0).
Output P2 = open-drain data/presence pin.
Contract:
- Wait for P4 falling then rising edge.
- If reset low width < 100 clocks: stay silent on P2 and halt cleanly.
- If reset low width >= 100 clocks: emit a 20-clock open-drain low presence pulse on P2 (then release), and then shift out fixed byte `0xC3` LSB-first on P2 (open-drain: `1` = release, `0` = low) advancing one bit per rising edge of P5 (8 rising edges total), releasing P2 after the 8th bit ends on P5 falling edge.
