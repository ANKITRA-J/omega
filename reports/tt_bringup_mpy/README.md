# MicroPython VM replay of the Tiny Tapeout bring-up self-test

[check_mpy.py](../../bringup/check_mpy.py) ran [tt_host.py](../../bringup/tt_host.py) verbatim inside the **real MicroPython v1.29.0 Unix VM** (Homebrew `micropython`, arm64 macOS), rather than CPython, against the frozen Verilated RTL at `554737d`.

`check_mpy.py` builds the same public-port `omega.so` library as [check.py](../../bringup/check.py) (into `build/tt_bringup_mpy/omega.so`) and calls `advance_ui` / `omega_reset` directly from MicroPython via its built-in `ffi` module behind mocked `machine.Pin` and `time.sleep_us` shims. `bringup/tt_host.py` and the original [CPython bring-up archive](../tt_bringup/) are unchanged. An agent helped write the runner and this report.

## Recorded results

See [host.log](host.log). Total wall time (including Verilator compile) was `19.8 s`. All 16 `PASS` lines after the header matched [reports/tt_bringup/host.log](../tt_bringup/host.log) byte for byte, ending at **`28,946,520` clocks** after reset with all pins released (`ui = 1`, `uio_oe = 0`).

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

Run from the repository root with `micropython` (with `ffi`), Python 3.9+, Verilator 5.054+, and Clang:

```sh
python3 bringup/check_mpy.py > build/tt_bringup_mpy/host.log
diff -u reports/tt_bringup_mpy/host.log build/tt_bringup_mpy/host.log
diff -u <(tail -n +2 reports/tt_bringup/host.log) <(tail -n +2 build/tt_bringup_mpy/host.log)
shasum -a 256 -c reports/tt_bringup/evidence.sha256
shasum -a 256 -c reports/tt_bringup_mpy/evidence.sha256
```

## Environment

- MicroPython `v1.29.0` (`2026-08-24`, `darwin [Clang 21.0.0]`, Unix port with `ffi`)
- Verilator `5.055 devel rev v5.054-354-g005ee501b (mod)`
- Apple clang `21.0.0` (`clang-2100.5.3.3`), Python `3.9.6` (launcher only; `tt_host.py` executes inside MicroPython)
- Frozen core: `554737d548d1ce9f98073ccb86909ce1a8aa3d44` (behavioral SRAM, nominal `60` clocks/µs)

## Scope and limitations

This closes the CPython-vs-MicroPython runtime gap in [reports/tt_bringup/](../tt_bringup/) — verifying MicroPython syntax, stdlib, arbitrary-precision integer shifts, and `machine.Pin` / `time.sleep_us` call shapes against the frozen RTL. It is still **simulation only**: there is no physical RP2040, ARM Cortex-M0+ interrupt/GC timing, carrier mux delay, pull-up rise time, or fabricated Tiny Tapeout die.
