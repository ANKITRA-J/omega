# Frozen `60 MHz` Sign-Off Derate & Uncertainty Audit

Read-only OpenSTA check on the frozen filled `60 MHz` checkpoint (`70f155b9db61f9bfaaff4f85eb8ef000f6ba2a178b6bdfa9de901a5ba5338ce2`, `build/physical/final/nl/tt_um_ankitraj_interval.nl.v`, `build/physical/final/spef/tt_um_ankitraj_interval.nom.spef`). Zero edits to RTL, constraints, routing, or GDS.

## Finding

The frozen sign-off `resolved.sdc` files from `bridge360/13-openroad-stapostpnr/*/resolved.sdc` **already enabled both**:
- `set_clock_uncertainty 0.2500 clk` (line `11`)
- `set_timing_derate -early 0.9500` (line `101`)
- `set_timing_derate -late 1.0500` (line `102`)

Re-running OpenSTA read-only with `set_clock_uncertainty -hold 0.100 [get_clocks {clk}]` (keeping `±5%` derating and `0.250 ns` setup uncertainty unchanged) produced:

| Corner (`60 MHz`, `16.666 ns`, `±5%` derate) | Setup slack (`0.250 ns` unc.) | Hold slack (`0.250 ns` unc.) | Hold slack (`0.100 ns` unc.) | Max-slew warnings |
| --- | ---: | ---: | ---: | ---: |
| `nom_slow_1p08V_125C` | **`+1.206608 ns`** | `+0.420016 ns` | **`+0.570016 ns`** | `0` |
| `nom_typ_1p20V_25C` | **`+5.986198 ns`** | `+0.172049 ns` | **`+0.322049 ns`** | `0` |
| `nom_fast_1p32V_m40C` | **`+8.527636 ns`** | `+0.016895 ns` | **`+0.166895 ns`** | `0` |

Baseline slacks (`0.250 ns` uncertainty) reproduced `reports/extracted.csv` to all six decimal places.

## Scripts

- `check_nom_slow_1p08V_125C.tcl`
- `check_typ.tcl`
- `check_fast.tcl` *(note: the trailing `reset_timing_derate` line at the end of `check_fast.tcl` errored as an unknown command after printing all baseline and `0.100 ns` hold-uncertainty slacks cleanly.)*

Note: these scripts reference the local LibreLane run directory `/tmp/omega-route.e6p5hr15` for the PDK `.lib` files and `resolved.sdc`, plus `build/physical/final/` for the netlist and SPEF.
