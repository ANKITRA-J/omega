# Reproduce the experiments

Use Python 3.11, Icarus Verilog 13, a C++17 compiler and make for the default suite. From a clean checkout use a Python environment and install the dependencies in test/requirements.txt. Run `make test`. The root runner handles paths containing spaces. The separate `test/Makefile` is the Tiny Tapeout CI entry point and needs a checkout path without spaces.

Use `make formal` with recent Yosys, yosys-smtbmc and Z3. For `make parity` use Verilator 5.054 and a C++20 compiler. `make mutations` uses isolated copies, requires assertion failures in the targeted tests and leaves the working RTL unchanged. `make waves` requests an FST. Each run in build/icarus, build/verilator or build/gate replaces that simulator's local results.

## Physical probe

Start in a clean checkout in a directory without spaces. The commands below are for the native Apple Silicon tool environment. Use a separate environment for physical work. Put the PDK, temporary directory and the checkout on volumes with free space. The PDK/tool versions correspond to the [Tiny Tapeout IHP action](https://github.com/TinyTapeout/tt-gds-action/tree/ttihp27a). This project uses the [SRAM example](https://github.com/TinyTapeout/ttihp-cmos5l-sram-example) power-stripe plugin.

```sh
git clone https://github.com/TinyTapeout/tt-support-tools.git tt
git -C tt checkout 18d837117bb87eb958fb0bd8702b498aed1652f7
python3.11 -m venv .flow
source .flow/bin/activate
export PDK=ihp-sg13cmos5l
export PDK_ROOT="$HOME/omega-pdk"
export DYLD_FALLBACK_LIBRARY_PATH="/opt/homebrew/lib:/usr/local/lib:/usr/lib"
grep -v '^klayout==' tt/requirements.txt > .flow/native.txt
python -m pip install -r .flow/native.txt -r test/requirements.txt \
  'librelane[tools]==3.1.0' 'klayout==0.30.14' 'verilator==5.54.0' \
  'lln-openroad==26.4.post6'
export VERILATOR_ROOT="$(python -c 'import pathlib,verilator; print(pathlib.Path(verilator.__file__).parent)')"
export PATH="$VERILATOR_ROOT/bin:$PATH"
ciel enable --pdk-root "$PDK_ROOT" --pdk-family ihp-sg13 e73adb4045731ddec21634146d536380057f6a26
python tools/physical.py runs/omega
```

On this Mac LibreLane's reporting code could not write its SDC dump to /dev/stdout. In the dedicated environment only, `python tools/macos_sdc.py` applies a reporting-only fix for 3.1.0. It saves a backup and leaves timing constraints unchanged. Run the physical probe with a new output directory on retries.

The probe factors the run into separate LibreLane invocations. It reads the normal post-CTS state, repeats resizer timing with all three corners, measures each corner separately and runs strict global routing with a 12% routing reserve. The standard config uses 30% reserve and permits reporting congestion. These experiments do not change Metal2 through Metal4 routing limits, clock period or timing derates. The post-route repair stage uses global wire estimates. This script stops before detailed routing. For a complete standard hardening run use the [Tiny Tapeout flow](https://tinytapeout.com/guides/local-hardening/). The stock workflow does not automatically add these experimental steps.

## Gate-level replay

```sh
make gates NETLIST="$(echo runs/omega/base/*-yosys-synthesis/tt_um_ankitraj_interval.nl.v)"
```

Use the unpowered synthesis netlist and the matching PDK root. The development checkout caches this netlist at build/synth/omega.v. It is ignored by Git. The runner uses functional standard cells and IHP SRAM simulation models. This is a zero-delay comparison. Delays for gate-level sign-off require a routed netlist and SDF.

The initial power grid check precedes the SRAM stripe extension. To inspect the actual extended network, open the ODB in the project-extendpowerstripes step with OpenROAD, and run `check_power_grid -net VGND` and `check_power_grid -net VPWR` separately. Save the VPWR errors and run `python tools/metal_check.py reports/power-warnings.log` against the same PDK. This compares the reported obstruction boxes with the SRAM Metal4 drawing layer only. Top-level connectivity still requires independent checking.

The staged experiment was run as individual commands. The helper collects those commands for a fresh checkout. It is not a substitute for sign-off.

## FPGA feasibility

With Yosys installed run `make fpga`. The same core and top-level ports are used. The ASIC SRAMs are replaced with synchronous full-word block memories. BIST, byte masking and macro delays are outside the FPGA adapter. The pin-level simulation uses the adapter before technology mapping. Yosys maps to Xilinx 7 series and writes build/xc7.json. It does not place or route a board-specific bitstream. A board integration still needs a clock, pin map, electrical constraints and a wrapper that converts the UIO input, output and enable buses to physical bidirectional pins.

The optional FPGA comparison uses the same output-change records as `make parity`. The local synthesis and physical evidence can be regenerated separately. The 17.857 ns analysis is a second timing constraint on the same global layout. It does not retune the fixed-clock firmware.
