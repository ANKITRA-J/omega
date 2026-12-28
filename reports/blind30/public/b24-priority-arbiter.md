# b24-priority-arbiter — Two-lane queue collector (P4=1 pulse, P5=2 pulses)

- **Category:** `E-MultiEngine`
- **Frozen target:** Interval Omega commit `554737d` (zero RTL edits)
- **Scoring:** `verification/bench/challenge.py` (exact bounded transitions, end released `(0,0)`, no IRQ/UO1-7, final status `0x10`)
- **Sealed hidden vectors SHA-256:** `2f7b57888f6d75b1da9ceead4962da412469a264d0c38b9bdc59336a2e9143db`

## Specification

Inputs: P4 (idles HIGH=16) and P5 (idles HIGH=32). Combined idle = 48.
Engines: E0 watches P4; E1 watches P5; E2 owns P2 (push-pull).
Contract:
- E0 waits for a P4 falling edge and sends token `0x01` (`data`) to E2.
- E1 waits for a P5 falling edge and sends token `0x03` (`data`) to E2.
- The two input events are separated in time. E2 receives two tokens in arrival order.
- For each received token, E2 shifts 2 bits LSB-first onto P2 at 16 clocks/bit (`0x01` -> HIGH then LOW; `0x03` -> HIGH then HIGH), releases P2 for 16 clocks, then handles the second token and halts. Tolerance: ±18 clocks.
