# Sealed Blind Wire-Identification Test on Physical Hardware (`pi3`)

This archive records a **commit-then-reveal blind hardware experiment** on the unmodified frozen Omega core (`554737d`) hosted on the Digilent Arty A7-35T (`XC7A35T-CSG324-1`) at `ps1.fpgas.online`, node `pi3`, built locally with `openXC7` at **36.0 MHz** (`45.98 MHz` achieved, [`timing/arty_blind_route.log`](timing/arty_blind_route.log); bitstream SHA-256 `e9b59aa8a6edb392893dc700fc54b0853b498ac8db904aeaf4d9d9b92ee0691a` in [`bitstreams.sha256`](bitstreams.sha256)). It is separate from the `182/182` 60 MHz Vivado totals in [`../board_60mhz/`](../board_60mhz/). An agent assisted with wrapper authoring, scripting and archiving.

## Method (commit-then-reveal)

- **Pure-passthrough wrapper ([`wrappers/arty_blind.v`](wrappers/arty_blind.v)):** zero capture, decode or protocol logic. `JA8` (`B18`, Raspberry Pi `BCM 21`) drives Omega `P4`; `A9` (`FT2232H` hardware UART `/dev/ttyUSB1`) drives Omega `P5`.
- **Passive 4-instruction listener ([`blind_listen_v2.hex`](blind_listen_v2.hex)):** `count 65; w: delay 4096; loop w; halt` runs for `~7.4 ms` (`266,240` clocks at `36.0 MHz`) with zero pin drives. Omega's built-in 512-word hardware trace SRAM logs every pin transition on `P4`/`P5` with `27.78 ns` `delta` resolution (and `1024`-clock idle rollovers).
- **Physical separation during the blind run ([`scripts/sealed_run.py`](scripts/sealed_run.py)):**
  1. `sealed_run.py` drew 30 shuffled trials with `secrets.SystemRandom()`, wrote `truth.json` and [`truth_sealed.sha256`](truth_sealed.sha256) (`4ab3d72d…`) **before** executing any trial, then drove the real physical wires and saved **only** Omega's raw hardware trace SRAM dumps to [`raw_traces.jsonl`](raw_traces.jsonl) (`dfc714f4…`, `261..271` entries/trial, `wrapped = 0` on all 30 trials).
  2. [`scripts/blind_classify.py`](scripts/blind_classify.py) ran locally on the host **while `truth.json` stayed on `pi3`**, reading only `raw_traces.jsonl` and locking [`predictions.jsonl`](predictions.jsonl) (`857281af…`).
  3. Only after `predictions_sealed.sha256` was written was `truth.json` downloaded and scored by [`scripts/blind_score.py`](scripts/blind_score.py).

## Results (first valid run, zero post-hoc tuning)

| Signal family | Physical wire | Count | Family ID | Exact decode |
|---|---|---:|---:|---:|
| Unknown **UART** (`19200`–`460800` baud, random byte, no `0x55` training) | `A9` (`FT2232H`) → `P5` | 6 | **6/6** | **6/6** |
| Unknown **PWM** (`240`–`400 µs`, duty `25`/`50`/`75%`) | `BCM 21` → `JA8` → `P4` | 6 | **6/6** | **6/6** |
| Unknown **Manchester** (`80`/`100`/`120 µs` half-bit, random byte) | `BCM 21` → `JA8` → `P4` | 6 | **6/6** | **6/6** |
| Unknown **PW-code** (6-bit word, `60`/`220 µs` high, `120 µs` low) | `BCM 21` → `JA8` → `P4` | 6 | **6/6** | **6/6** |
| **Glitch** (single isolated `60`/`120`/`200 µs` pulse) | `BCM 21` → `JA8` → `P4` | 3 | **3/3** | **3/3** |
| **Idle** (silent line) | `P4`/`P5` | 3 | **3/3** | **3/3** |
| **Total** | | **30** | **30/30** | **30/30** |

Measured timing matched the commanded waveforms tightly (e.g., PWM periods within `0.2 µs`: `239.9` vs `240 µs`, `300.0` vs `300 µs`, `399.8` vs `400 µs`; Manchester half-bits within `0.2 µs`; all six UART rates up to `460,800` baud recovered with exact byte values).

**Harness note (initial attempt before measurement):** The first attempt included `pin 0 z` in the listener with empty pin-ownership rules (`cfg=[]`), so Omega's hardware pin guard correctly vetoed and halted Engine 0 on cycle 1 (`entries = 1` on all 30 trials). Removing `pin 0 z` produced the pure passive listener above and this fresh cryptographically-sealed 30-trial run.

**Scope limits:** The classifier runs on the host computer using Omega's raw hardware edge timestamps — Omega itself performed passive edge capture in trace SRAM, not autonomous on-chip classification. Playback back over `JC1` (`U12`) was wired in the wrapper but not exercised in this suite. Stimulus families were drawn from the five known discrete classes above (`STD_BAUDS`, fixed PWM duty set `{25, 50, 75}%`), not arbitrary unseen protocols from outside those families.

## Offline Verification

```sh
(cd reports/board_blind && shasum -a 256 -c evidence.sha256)
python3 reports/board_blind/scripts/blind_score.py reports/board_blind
```
