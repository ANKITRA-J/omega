# Interval Ω

A four-engine programmable I/O processor for an 8×4 Tiny Tapeout slot on IHP SG13CMOS5L. Each engine has its own instruction SRAM. A byte can travel to another engine together with the measured duration of a bit. The receiver can then use that duration to schedule its own edges.

**60 MHz extracted timing passed.** On the filled four-engine layout, all three corners have zero setup, hold, slew, capacitance and fanout violations at 16.666 ns. Slow setup has +1.207 ns margin and fast hold has +0.0169 ns. Detailed routing and antenna checks each ended at zero. The [filled layout](reports/final-layout.png) passed 10/10 Tiny Tapeout prechecks, metal connectivity, boundary LVS and [all three timed replays](reports/timed-final.txt). **Device-level LVS and the VPWR grid check still fail.**

Both Arty A7-35T variants and the ULX3S demo meet their respective 25 MHz FPGA constraints in nextpnr. See [measured results](reports/README.md) and [remaining risks](BUGS.md). This branch uses a different instruction set and host interface from the single-engine Interval design.

## Watch a fault during concurrent traffic

With Python alone, run `python3 verification/bench/audit_results.py` to verify both manifests, decode the saved capture and recount the fault and mutation campaigns.

Run `make competition` with [these tools](docs/competition.md). The chip learns a UART rate, forwards C7 to an I²C target that stretches the clock, and serves a separate SPI controller. At cycle **2197** the fourth program tries to drive an open-drain pin high. The guard releases P7 and records the offending instruction. The first three engines finish. Their pin levels and output enables match a benign execution cycle for cycle. The host reads the trace and issues abort to reset the workload.

![Captured SPI, I²C and guard signals at the veto](reports/competition/concurrent.svg)

[Raw capture](reports/competition/concurrent.csv) · [Paired test](verification/bench/concurrency.py) · [25 applications and E0–E7 evidence](reports/competition/README.md) · [Competitor comparison](HANDOFF.md#how-to-compete-on-evidence) · [Plan](COMPETITION.md)

A separate UART to SPI test passed **10,000 paired fault trials** across five guard rules. The mode 0 SPI target passed **100,000 simulated transactions** and a [257-frame gate replay](reports/competition/timed.log) at each corner. The [burst generator](tools/stream.py) supports lengths 1–256. These results come from simulation.

**[Blind-30](reports/blind30/README.md)** tested 30 freshly authored synthetic tasks on the frozen ISA. The original sealed scorer passed **15/30 tasks (89/123 cases)**. After disclosure, a checker derived from the public briefs passed **30/30 (123/123)** on the same locked firmware and rejected **39/39** broken variants. The archive retains all original failures and explains timing assumptions, including the adaptive UART launch phase. This agent-run RTL experiment provides no external jury score or physical board evidence.

### Filled layout at 60 MHz

| Extracted corner | Setup slack (ns) | Hold slack (ns) | Setup / hold / slew / cap / fanout violations |
|---|---:|---:|---|
| Slow | +1.206608 | +0.420016 | 0 / 0 / 0 / 0 / 0 |
| Typical | +5.986198 | +0.172049 | 0 / 0 / 0 / 0 / 0 |
| Fast | +8.527636 | +0.016895 | 0 / 0 / 0 / 0 / 0 |

[Archived measurements and input hashes](reports/final-checks.json) · [SRAM controls](reports/sram-controls.json) · [Related IHP issue #239](https://github.com/IHP-GmbH/IHP-Open-PDK/issues/239) · [CMOS5L power stripe example](https://github.com/TinyTapeout/ttihp-cmos5l-sram-example)

![Filled Omega layout](reports/final-layout.png)

## Run the original fault demonstrations

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r test/requirements.txt
make selftest
python tools/test_run.py --filter live_fault
python tools/demo.py audit
```

On macOS, open `Omega-Status.command` to watch the latest local logs. It shows the last routing pass, provisional marker count and time since the latest message. When available, it also shows the PID holding the active log open. Closing the viewer leaves the build alone.

The simulator needs Icarus Verilog. `make selftest` builds a host ROM from the firmware, loads the four engines and sends a UART training byte followed by eight contiguous bytes. E2 computes the CRC of the received data. E3 independently decodes the SPI pin samples and computes a second CRC. The fixture compares the replies over the host SPI link.

| Run | E2 source CRC | E3 readback CRC | Expected indication |
|---|---|---|---|
| Clean | D1F173D7 | D1F173D7 | Pass |
| Flip return bit 19 | D1F173D7 | 67B0B9E0 | Mismatch |
| Reset and replay | D1F173D7 | D1F173D7 | Pass |

The output stays `00 FF 55 AA 81 01 FD 73` in all three passes. The injected fault affects the copy sampled by E3. The testbench decodes all 64 outgoing bits separately. See [the FPGA demo](docs/fpga.md) for the board controls and expected LEDs.

### Run with an external host

The [Arty A7-35T guide](docs/arty.md) covers two images with a 100 MHz input and a 25 MHz core. The standalone one uses buttons and LEDs. The external version loads the chip over SPI, receives a live payload from USB serial and sends it through four bidirectional Pmod pins. The host checks the CRCs before, during and after an injected error. The complete wire sequence has been exercised in simulation.

### Containing an open-drain violation

The second demonstration uses a different set of programs. The final command in the example prints the SPI words needed to load the same four programs. No board or external service is needed for simulation. On the development Mac the existing environment also works through `Verify-Interval.command`.

| Engine | Work performed during the test |
|---|---|
| E0 | Measures a 0x55 training byte on P4, samples the following UART byte and sends two copies with timing metadata |
| E1 | Uses the measured period to clock out the byte on P0, P1 and P3 |
| E2 | Accumulates an independent CRC-32/MPEG-2 over the forwarded bytes |
| E3 | Responds to P7 by trying to drive an open-drain line high during the second SPI transaction |

The programs run without host intervention between start and the final status read. E3 loses its pin on the attempted high. The interrupt and a frozen trace remain available while the other three engines finish. The transmitted bytes are B6, 4A, D3 and 81. The test checks the faulting program counter, line enables, SPI bit order and spacing, and CRC against Python's zlib with bit reflection. An independent [C++ receiver](verification/peer.cpp) also decodes both buses from the pin capture.

## Reproduce the work

```sh
make test       # assembler, instruction model, pin tests and C++ replay
make formal     # host, loader, guard and FIFO proofs with Yosys, yosys-smtbmc, Z3
make equivalence  # compare against Git revision 7f2d7a6
make mutations  # nine deliberately damaged copies in temporary directories
make sweep      # flip each of the 64 return bits, plus eight clean bursts
make parity     # also needs Verilator and a C++20 compiler
make lint
make status     # show local run logs and recorded extracted timing
make arty-sim   # both Arty board wrappers without hardware
make fpga       # verify the FPGA memory adapter and map to Xilinx 7 series
```

[Build instructions](docs/build.md) cover physical runs, the gate simulation and simulator versions. [Architecture and wire format](docs/architecture.md) describes cycle costs, configuration and trace decoding. [Firmware](firmware) includes all four SPI modes, a stretch-aware I²C write, UART, pulse measurement and programmable symbol generation. [AI use and attribution](AI_USE.md) lists the origin of the code.

The original burst firmware uses one preamble for eight bytes at a fixed rate. The generated variant chooses the burst length at assembly time. The short bridge example needs one training byte before each payload and time for the outgoing SPI transaction before the next training burst. Its input may change rate between bursts. It does not provide continuous clock recovery within a payload or support back-to-back asynchronous streams at arbitrary rates.
