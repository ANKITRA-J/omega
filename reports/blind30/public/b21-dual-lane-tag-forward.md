# b21-dual-lane-tag-forward — Two-engine token relay (E0 trigger -> E1 0x5A LSB)

- **Category:** `E-MultiEngine`
- **Frozen target:** Interval Omega commit `554737d` (zero RTL edits)
- **Scoring:** `verification/bench/challenge.py` (exact bounded transitions, end released `(0,0)`, no IRQ/UO1-7, final status `0x10`)
- **Sealed hidden vectors SHA-256:** `43559a7e530e6302bbc1d63e59eff16e9592da181a22f806cdc701dfa3639f44`

## Specification

Input pin P4 idles HIGH (16).
Engines: E0 watches P4 (no pins driven); E1 owns P2 (push-pull).
Contract:
- On P4 falling edge, E0 sends token `0x5A` (`data`) via queue to E1 and halts.
- E1 receives the token and emits `0x5A` LSB-first on P2 at 40 clocks/bit (`out 2 lsb pp @40`), then releases `pin 2 z` and halts.
- Tolerance: ±8 clocks.
