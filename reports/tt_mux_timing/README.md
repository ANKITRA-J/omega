# Tiny Tapeout external mux/pad delay budget (SPI mode 0)

This gate-level SDF sweep estimates how much external round-trip delay (`ui_in` + `uo_out`) the frozen filled design (`70f155b9…`, netlist `5c6b9d76…`) tolerates on the host SPI mode 0 interface at 60 MHz. An agent helped write [mux_tb.v](mux_tb.v), [run.py](run.py) and [plot.py](plot.py).

![SPI mode 0 external delay budget across three extracted SDF corners](mux_budget.svg)

## Setup

- Simulator: `Icarus Verilog version 13.0 (stable) (v13_0)` with `-gspecify -Ttyp`
- Core clock period: `16,666 ps` (~60.0 MHz); SPI `SCLK` half-period: `49,998 ps` (3 core clocks)
- Closed master aperture: `-2,000 / +1,000 ps` (`setup_ps > 2000` and `hold_ps > 1000`, zero bit errors and zero early errors across `96` sampled edges reading `0x4f4d00000000` then `0x4f4dffffffff`)
- Delay split: symmetric `ui_ps = total_ps // 2`, `uo_ps = total_ps - ui_ps`; coarse sweep `0..30,000 ps` in `1,000 ps` steps followed by binary search to `1 ps`
- Annotated paths per corner: `97,473` interconnect delays, `96` SRAM delays and `138,217` standard-cell paths

## Recorded results

See [sweep.log](sweep.log) and [sweep.csv](sweep.csv) (41 points per corner).

| Corner | Last passing (`total_ps`) | First failing (`total_ps`) |
|---|---:|---:|
| `nom_slow_1p08V_125C` | `7,682 ps` (`7.682 ns`) | `7,683 ps` (`7.683 ns`) |
| `nom_typ_1p20V_25C` | `9,410 ps` (`9.410 ns`) | `9,411 ps` (`9.411 ns`) |
| `nom_fast_1p32V_m40C` | `10,464 ps` (`10.464 ns`) | `10,465 ps` (`10.465 ns`) |

## Reproduction

Run from the repository root with `PDK_ROOT` set to the IHP SG13CMOS5L PDK, the local frozen GDS/netlist/SDF artifacts and Icarus Verilog 13.0:

```sh
python3 reports/tt_mux_timing/run.py
diff -u reports/tt_mux_timing/sweep.log build/mux_sweep/sweep.log
shasum -a 256 -c reports/tt_mux_timing/evidence.sha256
```

## Scope and limitations

These numbers are simulated gate-level margins for host **SPI mode 0** only (`ui_in` + `uo_out` round trip). They are not measured Tiny Tapeout shuttle mux delays or silicon results. Icarus Verilog suppresses cell timing checks (`$setup`/`$hold` warnings during compilation), so the testbench enforces the master aperture externally. Bidirectional `uio` timing, CAN/USB/ARP gate-level timing, package/bondwire parasitics and carrier PCB trace skew are outside this sweep.
