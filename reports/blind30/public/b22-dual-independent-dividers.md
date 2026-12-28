# b22-dual-independent-dividers — Two concurrent independent pulse responders

- **Category:** `E-MultiEngine`
- **Frozen target:** Interval Omega commit `554737d` (zero RTL edits)
- **Scoring:** `verification/bench/challenge.py` (exact bounded transitions, end released `(0,0)`, no IRQ/UO1-7, final status `0x10`)
- **Sealed hidden vectors SHA-256:** `27df2b63646da8a2f8f1a588f6e1c48c498b728618a0a3b73436bd9f6b43a992`

## Specification

Inputs: P4 (idles HIGH = 16), P5 (idles HIGH = 32). Combined idle = 48.
Outputs: E0 owns P0 (pp), E1 owns P1 (pp).
Contract:
- E0 waits for P4 falling edge, emits a 20-clock active-low pulse on P0, releases P0, and halts.
- Simultaneously E1 waits for P5 falling edge, emits a 35-clock active-low pulse on P1, releases P1, and halts.
- The two events overlap in time; neither lane may delay or corrupt the other. Tolerance: ±8 clocks.
