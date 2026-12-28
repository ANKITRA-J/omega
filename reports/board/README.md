# Physical Arty A7-35T hardware archive (`ps1.fpgas.online` · `pi3`)

Real hardware execution of frozen Interval Omega (`554737d` RTL, zero edits) on a remote Digilent **Arty A7-35T** (`xc7a35tcsg324-1`, `idcode 0x362d093`) hosted on `ps1.fpgas.online` node **`pi3`** (SSH port `10322`).

> **Node check note:** `pi21` (the only node with an active HLS video feed during this session) actually had a Tiny Tapeout Demoboard + RP2040 Pico (`ID 2e8a:0005`, `/dev/ttyACM1`) attached — not an Arty A7-35T. Nothing was flashed onto `pi21`. Probing `pi2, pi3, pi5, pi7, pi9, pi11, pi13, pi23` found only **`pi3`** online, exposing FT2232H (`0403:6010`), `/dev/ttyUSB0` (JTAG), `/dev/ttyUSB1` (USB-UART), and `xc7a35` (`idcode 0x362d093`).

## Flashed bitstreams (UTC `2026-12-28T14:00:53Z`)

Both images were programmed via `openFPGALoader -b arty` at `10.00 MHz` JTAG and reached `Load SRAM: 100.00%` / `ir: 1 isc_done 1 isc_ena 0 init 1 done 1`:

| Image | SHA-256 | OpenXC7 estimate | Purpose |
| --- | --- | --- | --- |
| `build/arty/omega-arty.bit` | `cb033346500879c0f2b70e7766ef61b67893b149281ce4aae3823c04a237b798` | `43.96 MHz` (25 MHz target) | Standalone autonomous loopback (no Pmod pins driven) |
| `build/arty_link/omega-arty-link.bit` | `fd00d3d011474d60d0ba2241a882c70bc431789b51f86dfe17a31de60e14537c` | `50.05 MHz` (25 MHz target) | External host SPI (`JA1–4`), arm (`JA7`), `flip19` (`JA8`), USB-UART (`A9` `/dev/ttyUSB1`), `JD1–4` unloaded |

## Hardware transport & pin checks

- `pi3` did not expose `/dev/spidev*` (no `spi_bcm2835` loaded), so SPI mode 0 ran in userspace over the exact same Pmod HAT ribbon pins (`BCM 8` CE0, `BCM 10` MOSI, `BCM 9` MISO, `BCM 11` SCLK, `BCM 19` arm, `BCM 21` fault injection) using `gpiozero` (`1g`/`7g`/`42g`/rate/cliff) and `lgpio` (`pi3-extended.jsonl`), plus `/dev/ttyUSB1`.
- Disarm / re-arm / final disarm probes on `JA7`:
  - `arm=0` → `000000000000` (`released: true`, no `0x4f4d` header)
  - `arm=1` → `4f4d00000000` (`"OM"` header verified)
  - final `arm=0` → `000000000000` (`released: true`)
- After downloading all logs (remote = local SHA-256 verified), `~/omega` was deleted from `pi3` and GPIOs `8, 9, 10, 11, 19, 21` were restored to `input`.

## Summary across all 6 raw logs

- **Valid bursts passed:** **`1,309 / 1,309` (`10,472` payload bytes), `0` errors, `0` retries** — every `clean`, injected `flip19`, and `recovery` burst matched the independent `zlib` CRC-32 reference.
- **Out-of-spec bursts cleanly rejected:** **`27 / 27`** (`525,000–3,000,000` baud), every one reporting `0x9bbd0050` (`frozen=1`, `E0=13 rejected`, `E1/E2=11 queue_timeout`, `E3=9 time_out` per `src/project.v:116` & `src/engine.v:106-109`).

| Log file | Valid pass | Out-of-spec reject | Notes |
| --- | ---: | ---: | --- |
| `pi3-bitbang-1g.jsonl` | `3` | `0` | First `115,200` smoke group (`24 B`, `1.57 s`, `gpiozero`) |
| `pi3-bitbang-7g.jsonl` | `21` | `0` | `9,600 → 460,800` baud, 7 rates (`168 B`, `11.099 s`) |
| `pi3-bitbang-42g.jsonl` | `126` | `0` | `9,600 → 460,800` baud, 6 groups/rate (`1,008 B`, `67.242 s`) |
| `pi3-rate-ceiling.jsonl` | `27` | `15` | `4,800 → 3,000,000` baud (`104×` span passed `4.8k–500k`) + disarm/arm probes |
| `pi3-cliff-fine.jsonl` | `1` | `6` | `500k` PASS, `576k–921.6k` rejected |
| `pi3-extended.jsonl` | `1,131` | `6` | Fine cliff (`480k–576k`), recovery tests, `72/72` corner payloads, `1,050/1,050` endurance (`8,400 B`, `143.66 s`, `lgpio`) |

## Measured baud cliff & recovery highlights (`25 MHz` clock)

In `tools/demo.py`, `E1` (`burst_spi`) configures `lower = 24` half-bit clocks (`48` clk/bit = **`520,833.33` baud** max at `25 MHz`):

| Requested baud | Clocks/bit @ 25 MHz | Result | Status word |
| ---: | ---: | --- | --- |
| `4,800` | `5,208.33` | PASS (`clean`/`flip19`/`recovery`) | `0x00000090` (`wrapped=1` on 512-entry trace ring, zero faults) |
| `9,600 → 515,000` | `2,604.17 → 48.54` | PASS | `0x00000010` |
| `520,000` | `48.08` | **PASS** | `0x00000010` |
| `525,000` | `47.62` | **REJECTED** | `0x9bbd0050` (`frozen=1`, `E0=13`, `E1/E2=11`, `E3=9`) |
| `530,000 → 3,000,000` | `47.17 → 8.33` | **REJECTED** | `0x9bbd0050` |

Measured cutoff matches the theoretical `25 MHz / 48` limit within **`0.16%`**.

- **Recovery after reject:** `921,600` (`0x9bbd0050`, `frozen=1`) → disarm/re-arm → `115,200` PASS (`0x00000010`).
- **Recovery after wrap:** `4,800` (`0x00000090`, `wrapped=1`) → `115,200` PASS (`0x00000010`).
- **Corner payloads (`72/72` PASS):** `0000000000000000`, `ffffffffffffffff`, `5555555555555555`, `aaaaaaaaaaaaaaaa`, `00ff55aa8101fd73`, `f00f0ff012345678`, `8000000000000001`, `0102040810204080` across `115,200 / 460,800 / 500,000` baud × `clean / flip19 / recovery`.
- **Endurance (`pi3-extended.jsonl`):** `350` groups (`1,050` bursts, `8,400` bytes) across `9,600 → 460,800` baud in `143.66 s`, zero errors.

## Scripts archived

- `scripts/pi3_rate_ceiling.py`, `scripts/pi3_cliff_fine.py`, `scripts/pi3_extended.py` — exact scripts run on `pi3`.
- The earlier `1g`/`7g`/`42g` logs used a temporary `gpiozero` bit-bang wrapper over `tools/arty_link.py` and `tools/endurance.py` (`pi3_bitbang_link.py`, replaced by the faster `lgpio` version in `scripts/pi3_extended.py`).

## Honest scope limits

- **No HLS camera / LED video** on `pi3` (`https://ps1.fpgas.online/live/pi3.m3u8` was unavailable during this session).
- **No independent `JD` logic-analyzer trace** (`Arty JD` is physically unconnected on `ps1.fpgas.online`).
- **Userspace bit-bang SPI mode 0** (`gpiozero`/`lgpio`) rather than kernel `/dev/spidev*`.
- **Host-requested baud rates** (not independently oscilloscope-measured).
- **Pi ↔ Arty A7-35T wire runs only** — not commercial ICs, and `omega-arty-link.bit` covers the `burst` workload (not the 4-engine concurrent `UART→I²C + SPI + P7 veto` demo).

## Update — 4-engine concurrent veto live on `pi3` (`omega_arty_veto`)

A separate Arty A7-35T wrapper (`veto_wrapper/arty_veto.v`, reusing the exact unmodified `src/` RTL and the same `pi3` `JA1–4` / `JA7–8` / `A9` pinout, `JD1–4` Hi-Z) was built, simulated, flashed, and verified live on `pi3` (`xc7a35`, `idcode 0x362d093`, UTC `2026-12-28T16:56:05Z`).

- **Simulation (`veto_wrapper/arty_veto_tb.v`):** `3/3` PASS (`CLN1`, `VETO`, `REC2`, `irq_cyc=81`).
- **OpenXC7 build (`25 MHz` target):** **`44.42 MHz` est.**, `2,192,213` bytes, SHA-256 `ac8539bfe272fbe4d161cc8f6301d7045a4748c0d5ad306fe3db76dcc9b85147`.
- **Program:** `openFPGALoader -b arty` → `Load SRAM: 100.00%`, `ir: 1 isc_done 1 isc_ena 0 init 1 done 1`.
- **Peer protocol:** While `arm=1`, `JA1–4` talks directly to the unmodified Omega core (`0x4f4d`). While `arm=0` (Omega in reset), `JA1–4` shifts out a frozen `128`-bit `"VT"` (`0x5654`) capture from the independent on-FPGA peer: I²C target `0x52` (with real `230`-clk open-drain clock stretch and ACKs), SPI controller sending `0xC3 0x25 0x19`, and `P7`/`IRQ` pad monitor.
- **Host framing:** `veto_wrapper/pi3_veto_run.py` prepends `WAKE_RX` (`scale 10`, `2.68 s` @ `25 MHz`) on `E0`/`E1`, `scale 10` on `E2`'s `next: seek 3 0 16` loop and `E3`'s initial wait (so host SPI readback never hits the `2.6 ms` timeout), and halts `E0` after byte 1 (so expected `status & ~0x80` is `0x00000014` clean / `0x20000054` vetoed).
- **Live result (`pi3-concurrent-veto.jsonl`, SHA-256 `86f2d22176d75ab2ff51c07e320a8e14f3eff2f9e283402fdfa46617379568ed`):** **`12/12` cases PASS** across **`57,600`, `115,200`, `230,400`, and `460,800` baud** (`clean → veto → recovery` at every rate):
  - All 4 `clean` & 4 `recovery` cases: `st=0x00000094`, `spi=0xa5c325`, `i2c=0xa4:<exact byte>`, `i2c_stops=1`, `i2c_acks=0`, `max_scl_gap=303`, `p7_low=1`, `p7_forbidden=0`, `irq=0`.
  - All 4 `veto` cases: `st=0x20000054` (`E3=2`, `frozen=1`), `spi=0xa5c325`, `i2c=0xa4:<exact byte>`, `i2c_stops=1`, `i2c_acks=0`, `max_scl_gap=303`, `p7_low=1`, `p7_forbidden=0` (guard prevented forbidden drive from reaching pad `P7`), `irq=1`, `irq_during_i2c=1`, `irq_during_spi=1`, `irq_cycle=82`, bit-identical trace word `0x2c180613` (`cause=2, eng=3, pc=6` = original `pc=4` + 2 `scale` words).
- **Cleanup:** `~/omega` deleted from `pi3` and GPIOs `8, 9, 10, 11, 19, 21` restored to `input`.
- **Honest scope note:** The I²C target, SPI controller, and `P7` monitor lived inside the same `xc7a35` FPGA fabric alongside the untouched Omega core, while the Pi drove real `JA1–4`/`JA7–8` and `/dev/ttyUSB1` wires. This is stronger than simulation, but not external commercial ICs.

## Frozen `60 MHz` STA derate audit (`sta_derate_check/`)

See `sta_derate_check/README.md`: the frozen `60 MHz` sign-off (`70f155b9…`) **already applied `±5%` timing derating (`-early 0.95 -late 1.05`) and `0.250 ns` clock uncertainty** in `resolved.sdc`. Read-only OpenSTA at `0.100 ns` hold uncertainty yields `+0.570 ns` (slow), `+0.322 ns` (typ), and **`+0.167 ns` (fast)**, all with `0` max-slew warnings.

## Next step (wrapper handoff — completed above)

The 4-engine concurrent-veto Arty wrapper is now built, simulated, verified live on `pi3`, and archived under `veto_wrapper/` and `pi3-concurrent-veto.jsonl`. Remaining work before publishing is purely documentation/packaging (finishing `reports/blind30/spec_audit/`, updating `README.md`/`AI_USE.md`/`BUGS.md`/`HANDOFF.md`/`COMPETITION.md` with clean `"agent"` wording and the `±5%` derate + `0.250 ns` uncertainty note, optional Omega PDF/video, and private CI check when ready).
