# Pre-silicon Tiny Tapeout bring-up self-test

[tt_host.py](../../bringup/tt_host.py) is a standalone RP2040 MicroPython bring-up script for the Tiny Tapeout carrier. It uses only `machine.Pin` and `time.sleep_us`, takes the carrier GPIO numbers in `info.yaml` bit order (`ui[0..7]`, `uo[0..7]`, `uio[0..7]`), and checks Omega through the public 48-bit host SPI port alone.

[check.py](../../bringup/check.py) ran `tt_host.py` verbatim against the frozen Verilated RTL at `554737d` through a mocked `machine.Pin` shim at a nominal 60 MHz core clock (`60` clocks per modeled microsecond, external `uio` pulled low, zero internal register peeks). An agent helped write the driver, shim and check script.

## Recorded results

See [host.log](host.log). Total runtime was `28,946,520` clocks after reset, ending with all pins released (`ui = 1`, `uio_oe = 0`).

| Check | Outcome |
|---|---|
| Host signature and loader CRC | Signature `0x4f4d`, bad CRC-32 rejected (`status 0x20`, fault `1`), `RUN` blocked |
| Instruction SRAM | `4 × (255 IMM readbacks + HALT)` via debug single-step |
| Inter-engine queues | `Q0..Q3` full, simultaneous pop, registered credit retry, FIFO `5/5` |
| Circular trace memory | Wrap verified, next pointer `1`, `HALT` stop PC `7`, `511` retained transitions |
| Hardware codec | `CRC-16/CCITT-FALSE("123456789") = 0x29b1` |
| Guard veto causes 1–6 | Status `0x00010050`–`0x00060050`, traces `0x10000200`, `0x20000200`, `0x30040400`, `0x40040300`, `0x50080400`, `0x60000000`; all released |
| Abort and recovery | Cleared to status `0` and IRQ `0` |

## Reproduction

Run from the repository root with Python 3.11+, Verilator 5.054+ and assertions enabled:

```sh
python3 bringup/check.py > build/tt_bringup/host.log
diff -u reports/tt_bringup/host.log build/tt_bringup/host.log
shasum -a 256 -c reports/tt_bringup/evidence.sha256
```

## Scope and limitations

This is pre-silicon bring-up readiness evidence in simulation only. The script has not yet been executed on a physical RP2040 or a fabricated Tiny Tapeout die. The mocked `sleep_us` assumes an exact `60` clocks per microsecond and omits carrier mux delay, pull-up rise times and signal integrity effects.
