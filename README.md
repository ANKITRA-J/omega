# Interval Ω

A four-engine programmable I/O processor for an 8×4 Tiny Tapeout slot on IHP SG13CMOS5L. Each engine has its own instruction SRAM. A byte can travel to another engine together with the measured duration of a bit. The receiver can then use that duration to schedule its own edges.

**Development build.** The clock target is 60 MHz. Physical closure is open. See [measured results](reports/README.md) and [remaining risks](BUGS.md). This branch uses a different instruction set and host interface from the single-engine Interval design.

## Start with the fault during a transfer

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r test/requirements.txt
python tools/test_run.py --filter live_fault
python tools/demo.py audit
```

The simulator needs Icarus Verilog. The last command prints the SPI words needed to load the same four programs. No board or external service is needed for simulation. On the development Mac the existing environment also works through `Verify-Interval.command`.

| Engine | Work performed during the test |
|---|---|
| E0 | Measures a 0x55 training byte on P4, samples the following UART byte and sends two copies with timing metadata |
| E1 | Uses the measured period to clock out the byte on P0, P1 and P3 |
| E2 | Accumulates an independent CRC-32/MPEG-2 over the forwarded bytes |
| E3 | Responds to P7 by trying to drive an open-drain line high during the second SPI transaction |

The programs run without host intervention between start and the final status read. E3 loses its pin on the attempted high. The interrupt and a frozen trace remain available while the other three engines finish. The transmitted bytes are B6, 4A, D3 and 81. The test checks the faulting program counter, line enables, SPI bit order and spacing, and CRC against Python's zlib with bit reflection. An independent [C++ receiver](verification/peer.cpp) also decodes both buses from the pin capture.

## Reproduce the work

```sh
make test       # assembler, pin tests and C++ capture replay
make formal     # Yosys, yosys-smtbmc, Z3
make mutations  # four deliberately damaged copies in temporary directories
make parity     # also needs Verilator and a C++20 compiler
make lint
make fpga       # verify the FPGA memory adapter and map to Xilinx 7 series
```

[Build instructions](docs/build.md) cover physical runs, the gate simulation and simulator versions. [Architecture and wire format](docs/architecture.md) describes cycle costs, configuration and trace decoding. [Firmware](firmware) includes all four SPI modes, a stretch-aware I²C write, UART, pulse measurement and programmable symbol generation. [AI use and attribution](AI_USE.md) lists the origin of the code.

The short bridge example needs one training byte before each payload and time for the outgoing SPI transaction before the next training burst. Its input may change rate between bursts. It does not provide continuous clock recovery within a payload or support back-to-back asynchronous streams at arbitrary rates.
