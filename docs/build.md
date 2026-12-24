# Reproduce the results

All commands start in the repository root. No board, paid software or account is needed. Physical builds use a lot more disk and time than simulation. Keep the hardening checkout, PDK root and physical tool environment in paths without spaces. The local RTL runner handles spaces.

## RTL and assembler

Use Icarus Verilog 13, make and Python 3.11. To create a fresh environment on a Mac with Homebrew, install missing tools only.

```sh
brew install icarus-verilog python@3.11 yosys z3
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r test/requirements.txt
make test
make mutations
make formal
make waves
```

The assembler needs only the Python standard library. To assemble without a simulator, run the first line below. The second emits a complete host command stream for register 0 set to 0xA6. The last regenerates SPI and I²C sources, replacing any edits to those eight files.

```sh
python3 tools/asm.py programs/uart.asm
python3 tools/asm.py programs/uart.asm --host --data 0xa6
python3 tools/examples.py
```

Run `make lint` with Verilator and Icarus on PATH. Use a recent Yosys with the `chformal -lower` pass, yosys-smtbmc and Z3 for formal. The local harness prints the proof status. The negative tests intentionally show failed simulation assertions. They return success only when the intended tests reject the mutations.

The top-level runner places complete FST traces, sampled CSVs, XML and logs under build/rtl and build/gl. View an FST with GTKWave or Surfer. Simulation samples are compared at falling clock edges, after rising-edge updates settle. The CI entry point remains [test/Makefile](../test/Makefile).

## Physical flow

Use a clean, committed local checkout for the metadata. For a checkout whose path contains spaces, make a local copy with `git clone --no-local . /tmp/interval-build` into a new directory, change to that directory and work there. This copies committed files only. The support tools are a separate dependency. Do not run a fresh hardening command over a run you need to keep, since tt_tool replaces runs/wokwi.

The following is the [Tiny Tapeout local flow](https://tinytapeout.com/guides/local-hardening/) with versions from the [ttihp27a action](https://github.com/TinyTapeout/tt-gds-action/blob/ttihp27a/action.yml). The default command uses Docker. Native Apple Silicon notes follow. The template's GDS workflow can run after a separately authorized publication.

```sh
git clone https://github.com/TinyTapeout/tt-support-tools.git tt
git -C tt checkout 18d837117bb87eb958fb0bd8702b498aed1652f7
python3.11 -m venv .flow
source .flow/bin/activate
export PDK=ihp-sg13cmos5l
export PDK_ROOT="$HOME/interval-pdk"
python -m pip install -r tt/requirements.txt librelane==3.1.0
python tt/tt_tool.py --pdk "$PDK" --create-user-config
python tt/tt_tool.py --pdk "$PDK" --harden
python tt/tt_tool.py --pdk "$PDK" --print-warnings
python tt/tt_tool.py --pdk "$PDK" --print-stats
python tt/tt_tool.py --pdk "$PDK" --create-tt-submission
```

The last command packages files into a local directory. It does not submit anything. A clean run must finish, including the sign-off steps. An intermediate GDS alone is insufficient.

## Native Apple Silicon build used here

The host had Homebrew Cairo and no Docker. The native route uses the same tt_tool and LibreLane configuration with the following changes to environment setup. Create and activate a separate Python 3.11 virtual environment named .flow at a path without spaces. Keep the TT version of the other dependencies. The tools extra needs a newer KLayout Python module than the separate TT support tools pin. Version 0.30.14 also falls inside TT precheck's range. The KLayout **executable** is separate from its Python module. Install the standalone arm64 edition from [KLayout](https://www.klayout.de/build.html) and put its Contents/MacOS directory on PATH. Confirm `klayout -b -v`.

```sh
export PDK=ihp-sg13cmos5l
export PDK_ROOT="$HOME/interval-pdk"
export DYLD_FALLBACK_LIBRARY_PATH="/opt/homebrew/lib:/usr/local/lib:/usr/lib"
grep -v '^klayout==' tt/requirements.txt > .flow/tt-native.txt
python -m pip install -r .flow/tt-native.txt -r test/requirements.txt \
  'librelane[tools]==3.1.0' 'klayout==0.30.14' 'verilator==5.54.0' \
  'lln-openroad==26.4.post6'
export VERILATOR_ROOT="$(python -c 'import pathlib,verilator; print(pathlib.Path(verilator.__file__).parent)')"
export PATH="$VERILATOR_ROOT/bin:$PATH"
ciel enable --pdk-family ihp-sg13 e73adb4045731ddec21634146d536380057f6a26
python tt/tt_tool.py --pdk "$PDK" --create-user-config
python tt/tt_tool.py --pdk "$PDK" --harden --no-docker
```

On this Mac the first run stopped during reporting with `cannot write file /dev/stdout`. The isolated LibreLane installation needed the small reporting-only change below before retrying. Apply it **only** if that error occurs and only in a disposable environment. The original timing command still writes exactly the same constraints. The replacement prints the file back to the original report stream. No clock values, routing rules or acceptance checks change.

```sh
python tools/macos_sdc.py
python tt/tt_tool.py --pdk "$PDK" --harden --no-docker
python tt/tt_tool.py --pdk "$PDK" --create-tt-submission
```

## Local precheck and gate simulation

With the matching PDK installed, KLayout and Magic on PATH, use the following from the project root. TT's separate precheck job installs its own [dependencies](https://github.com/TinyTapeout/tt-support-tools/blob/main/precheck/requirements.txt). The native build used the compatible combined environment above. Use the actual GDS and matching LEF and Verilog in the same directory. The precheck command relies on the indicated working directory to find the golden DEF.

```sh
ROOT="$PWD"
(cd tt/precheck && python precheck.py --gds "$ROOT/tt_submission/tt_um_ankitraj_interval.gds" --tech "$PDK")
python -m pip install -r test/requirements.txt
make gates
for signal in uart spi i2c; do
  cmp "build/rtl/output/$signal.csv" "build/gl/output/$signal.csv" || exit 1
done
```

Run `make test` first for the reference CSVs. For pre-layout gate simulation, use `python tools/regression.py --gates runs/wokwi/*-yosys-synthesis/tt_um_ankitraj_interval.nl.v`. Both variants use functional IHP models and the unpowered netlist. No delays are annotated. Check static timing separately. The gate runner replaces build/gl on each invocation.

## Provenance

| Component | Revision in this run |
|---|---|
| [IHP template](https://github.com/TinyTapeout/ttihp-verilog-template) | main at 3b87b05b738e62103995470f655c4d218d6407fb |
| GDS action inspected | ttihp27a at cb8b42247b1281559588339aa31dc0229e10a273 |
| TT support tools | 18d837117bb87eb958fb0bd8702b498aed1652f7 |
| LibreLane and Ciel | 3.1.0 and 3.3.0 |
| PDK | ihp-sg13cmos5l at e73adb4045731ddec21634146d536380057f6a26 |
| Synthesis and physical implementation | Pyosys 0.72, lln-openroad 26.4.post6, OpenROAD 815563c764 |
| Physical checks | Magic 8.3.706, Netgen 1.5.336, KLayout 0.30.14 |
| Verification | Icarus 13.0, cocotb 2.1.0, Verilator 5.054, standalone Yosys 0.71+post, Z3 5.5.0 |

The template action uses the moving support-tools main branch. Recheck the current tag, PDK and tools when preparing the final entry. A later run can produce different placement, timing and layout bytes.
