# Running the tests

The local entry point is `make test` at the project root. See [build instructions](../docs/build.md) for dependencies. For the unmodified Tiny Tapeout invocation, use a checkout and virtual environment without spaces, then run the following commands from this folder.

```sh
make -B
python -m cocotb_tools.check_results results.xml
```

After local hardening and packaging, set PDK and PDK_ROOT as in the build instructions and run the following.

```sh
cp ../tt_submission/tt_um_ankitraj_interval.v gate_level_netlist.v
make -B GATES=yes
python -m cocotb_tools.check_results results.xml
```

Open `tb.fst` with GTKWave or Surfer. The template testbench exposes the same pins for both runs. The host drives the device through those pins for every test. The CSVs under output are sampled by the monitors. The top-level Makefile stages temporary copies and saves outputs under build/rtl or build/gl.
