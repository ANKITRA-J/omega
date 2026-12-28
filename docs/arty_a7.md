> **Superseded by [the Arty A7 hardware guide](arty.md).** This historical probe assumed a 25 MHz input on a 100 MHz oscillator pin. Do not program its bitstream. Use the PLL-based targets in the current guide.

# Arty A7-35T toolchain & probe results (historical agent handoff)

This records the native Apple Silicon `openXC7` toolchain now installed on this machine and an isolated **Arty A7-35T (`xc7a35tcsg324-1`)** loopback build executed against commit `1f99182` without modifying `src/`, `fpga/`, `Makefile`, or `reports/design.sha256`.

Raw artifacts (gitignored) are saved under `build/arty_a7/`:
- `build/arty_a7/hardware.bit` (`2.1 MB`, SHA-256 `744961584858a6b42b64c2fa94db8ee91a0eb6b4e0582b8fc4019859c3e2e634`)
- `build/arty_a7/build_25mhz.log` (full Yosys + `nextpnr-xilinx` + `fasm2frames` + `xc7frames2bit` output)
- `build/arty_a7/arty_a7.v`, `build/arty_a7/arty_a7.xdc`, `build/arty_a7/apio.ini`

## Installed native toolchain (no Docker, Nix, or sudo)

Installed via **Apio 1.7.0** (`~/.local/share/apio-venv`, symlinked to `~/.local/bin/apio`; `~/.local/bin` added to `~/.zprofile`):

- `~/.apio/packages/openxc7` (`2026.11.28`, `1.6 GB`): `nextpnr-xilinx`, `fasm2frames`, `xc7frames2bit`, `xc7pll`, `bit2fasm`, `bitread`, `bbasm`, `fasm`, `xc7patch`, `prjxray-db`, and chipdbs (including `xc7a50t`/`xc7a35t`, `xc7a100t`).
- `~/.apio/packages/oss-cad-suite` (`2026.11.28`, `1.9 GB`): `yosys` (`0.71+77`), `openFPGALoader`, `nextpnr-ecp5`, `ecppack`, `verilator`, `sby`, `z3`, `iverilog`.
- `~/.apio/packages/definitions` (`2026.11.11`, `6.4 MB`): includes `arty-a7-35t`, `arty-a7-100t`, `ulx3s-85f`.
- `~/.apio/packages/verible` (`2026.10.22`, `24 MB`).
- `/usr/bin/ssh` and `/usr/bin/scp` are available for remote `ps1.fpgas.online` access.

Note: do not blindly prepend all of `~/.apio/packages/oss-cad-suite/bin` to global `PATH` (it bundles its own `python3`/`yosys`/`z3`). Run `apio build` directly, or source `~/.apio/packages/openxc7/environment` in a subshell when invoking `openxc7` tools directly.

## Apples-to-apples build comparison (25 MHz constraint)

`omega_arty_a7` wraps the exact same `omega_selftest` fixture and 11 ports (`clk`, `restart`, `inject`, `led[7:0]`) as `fpga/ulx3s.v`. Total build time: **103.14 s**.

| Metric | Arty A7-35T (`xc7a35tcsg324-1`) | ULX3S (`LFE5U-85F-6BG381`) |
|---|---:|---:|
| Achieved Fmax | **44.62 MHz** (`51.40 MHz` pre-route) | **36.05 MHz** |
| Critical path | `22.41 ns` (`4.53` logic + `17.89` routing) | `27.74 ns` (`6.82` logic+clk2q+setup + `20.92` routing) |
| Critical endpoints | `host` -> `E0` -> `E1 returns.0.1/DPR3_1.WE` | `E1 ir` -> `E1 dt_max` |
| LUTs / Comb | `12,242 / 20,800` `SLICE_LUTX` (58%, 6-LUT) | `14,658 / 83,640` `TRELLIS_COMB` (17.5%, 4-LUT) |
| Flip-Flops | `3,738 / 41,600` (8%) | `3,656 / 83,640` (4.4%) |
| Block RAM | `5 / 100` `RAMB18E1` (5%) | `7 / 208` `DP16KD` (3.4%) |
| DSP / Mult | `1 / 90` `DSP48E1` (1%) | `1 / 156` `MULT18X18D` (0.6%) |
| Carry chains | `557 / 8,150` `CARRY4` (6%) | (in `TRELLIS_COMB`) |
| I/O / Clock buf | `11 / 210` (5%), `1 / 32` `BUFGCTRL` (3%) | `11 / 365` (3%), `1 / 56` `DCCA` (1.8%) |
| Bitstream size | `2.1 MB` (uncompressed `.bit`) | `494 KB` (compressed `.bit`) |

Yosys wrapper synthesis reported `7,337` est. LCs (vs `6,501` est. LCs core-only in `reports/xc7.rpt`).

## Important warnings & non-claims

- **Do not upload `build/arty_a7/hardware.bit` to `ps1.fpgas.online` yet.** Arty A7's physical `E3` oscillator is **100 MHz**, whereas this apples-to-apples probe constrained `E3` directly at `25 MHz` with no clock divider or MMCM.
- `nextpnr-xilinx` printed: `clock-tree: no clock delays measured for xc7a50t, global clocks keep their routed delay`.
- This image is still an **internal digital loopback** fixture; no physical Arty A7 run has occurred.

## Historical follow-up steps

1. **Real `fpga/arty_a7` hardware target (`ps1.fpgas.online`):**
   - Add a `100 MHz -> 25 MHz` clock generator (`MMCME2_BASE` or `/4` divider; `xc7pll` is available in `openxc7`) with proper `create_clock -period 10.000` on `E3`.
   - Expose real protocol/host pins on Pmod `JA`/`JB`/`JC` (the `ps1.fpgas.online` Arty A7 boards attach to a Raspberry Pi 3B via a Digilent Pmod HAT: `JA->JA`, `JB->JB`, `JC->JC`; documented examples map `JA-1` -> Pi GPIO 24 / `SPI0_CE0`, `JA-2` -> Pi GPIO 19 / `SPI0_MOSI`, and serial console `/dev/ttyUSB1` — confirm against the assigned board wiki before driving outputs).
   - Build locally with `apio build` (using `board = arty-a7-35t`), then upload over SSH/SCP (`scp -P <port> top.bit pi@ps1.fpgas.online:Uploads` and `openFPGALoader -b arty Uploads/top.bit` on the Pi) to run real wire-level Pi <-> FPGA tests plus fault injection.
2. **Close the remaining ASIC release items (see `BUGS.md`):**
   - Detailed route -> extracted RC @ 60 MHz -> GDS -> `layout.png` -> Magic/KLayout DRC -> Netgen/direct-GDS LVS -> final antenna -> TT precheck (resolve the 96 `imem1`/`imem2` initial off-grid pin warnings and 49 `PSM-0043` VPWR overlap warnings / failed OpenROAD grid check).
   - 3-corner SDF gate-level simulation against the routed netlist.
   - Expand `formal/` (temporal `guard` rules, loader-to-pad safety, 4-engine isolation), grow mutations beyond 5, and add an independent ISA golden model (`verification/peer.cpp` is capture-only).
   - Push to a public GitHub repo with green Actions CI, then add post-freeze protocol firmware without editing RTL.
