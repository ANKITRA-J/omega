# What was actually tested

The regression treats the design as a packaged chip. The testbench instantiates only the Tiny Tapeout top level. Every word reaches memory via the external request/acknowledge interface. Monitors sample output values and enables, drive protocol inputs, and read results over the host pins. No test preloads internal memories, forces internal signals or depends on synthesized hierarchy.

## Results on 25 December 2026

The same nine cocotb tests ran at three abstraction levels using Icarus 13 and the template's test Makefile. Each run simulated 3.70936 ms. CSV exports of the UART pair, mode 0 SPI and stretched fast I²C read matched byte for byte across all three runs. The traces below are samples from the RTL run. The table of [measured run results](../reports/simulation.csv) is generated from each run's XML.

| Level | Tests passed | What this checks |
|---|---:|---|
| RTL | 9/9 | Original Verilog behavior |
| Yosys mapped netlist | 9/9 | Logic after standard-cell mapping |
| Routed netlist | 9/9 | Functional IHP cells after placement, clock tree, routing and fill |
| Python unit tests | 4/4 | Golden opcodes, error cases, byte stream and regenerated sources |
| Fault injection | 3/3 detected | Each deliberately broken copy triggered its intended check |
| Formal | Base and induction passed | Scoped safety properties described below |

![Pin samples from UART, SPI and I²C tests](waveforms.svg)

The plot starts at the first UART start bit. In the other panels it starts on the first executed instruction. Each sample spans 20 ns. A high controller-low or target-low trace means that participant is pulling SDA down. A real pull-up takes time to charge the bus capacitance. The simulation resolves a released line immediately.

## Checks and why they matter

| Test | Stimulus and independent check |
|---|---|
| uart | Load one program once, change register zero and run four frames. Check every clock of idle, start, eight data bits, stop and halt for 55, 00, FF and A6 hex. |
| serial_edges | Send A5 and 3C back to back with exactly one stop bit. Drive off-edge RX bits of 429 and 439 clocks around the nominal 434. A low stop must set the framing flag. |
| spi | Model the other end of the wire from select and clock transitions. Observe 16 edges, 16 clocks per half-period and eight samples in each of the four modes. Check both directions with fixed and seeded data. |
| i2c | Resolve open-drain outputs against a target, detect START/STOP and verify address, ninth clocks, data, ACK and NACK. Check nominal 100/400 kHz profiles, a 37-clock stretch, address refusal, data refusal and a clock stuck low until timeout. |
| latency | Change P5 between clock edges. Sweep widths 1, 2, 17, 30, 31, 32, 33, 257 and 4096 clocks, then hold it high past the deadline. Check the timestamp, threshold, fault PC and output release. |
| controls | Try empty, partial, overflowing and illegal programs, an exhausted loop, invalid target and sequential fall off word 63. Exercise writes while busy, abort, deselection and reset while driving. |
| datapath | Check immediate shift direction, parallel update, jump, handshake latency and all 16 host-accessible register values. |
| random_edges | Seed 0x5A13 generates 24 programs of 28 operations plus HALT. A separate Python model uses bit strings and per-pin arrays to compare both buses on every cycle. The generator covers PIN, IMM, OUT, DELAY and BUS. |
| autobaud | Send 0x55 and a payload with periods 434, 868, 428 and 880 clocks without reloading. Verify data and rate indication. A 625-clock start falls into the reject band. |

The I²C monitor checks minimum low/high intervals of 235/200 clocks at 100 kHz and 65/30 clocks at 400 kHz, following the [NXP I²C specification, table 11](https://www.nxp.com/docs/en/user-guide/UM10204.pdf). The program budgets 250/250 and 70/55 for the repeated data cycles with ideal pull-ups. The address-to-data transition can take extra instruction clocks. These are nominal rates. A slow rising edge or clock stretching lengthens the transaction.

## Negative controls

`make mutations` changes temporary copies, runs only the relevant test and requires both the expected failing test name and its specific diagnostic. A compiler error, missing test result or surviving mutation is a failure of this check.

| Deliberate mistake | Observed rejection |
|---|---|
| Increase UART OUT from 433 to 434 clocks | Bit 2, cycle 0 has the wrong TX value. |
| Force OUT enable on even when sending an open-drain one | The I²C monitor sees zeros where the target should see address bits. |
| Replace inclusive LATE with a strict comparison | A 32-clock pulse is classified as short. |

## Formal scope

[The harness](../formal/safety.sv) drives arbitrary words, pin levels, lengths and data. It assumes a reset on entry, excludes a new start or loader error while running or faulted, and forbids simultaneous start and loader error. These are interface contracts of the engine. There is no assumption that instructions are legal. The check uses five base steps plus successful temporal induction with Yosys SMTBMC and Z3. The [proof log](../reports/formal.txt) records both passes.

- A clear produces idle state, no enabled pins, zero outputs and cleared visible data.
- A nonzero fault implies idle state and no output enables.
- Idle pins hold their state without clear or a loader error.
- From clear, a stream restricted to low/release PIN, open-drain OUT and zero BUS data cannot raise an output value. Other instructions are unrestricted. The property concerns logical values, not analog glitches.
- For a valid first WAIT with a nonempty program, a match advances immediately. A mismatch with a one-sample budget faults. A mismatch with more budget holds the PC.

The [loader harness](../formal/loader.sv) proves a second set of properties with ten base steps and successful induction. A symbolic address stands for any of the 64 locations. Every committed location must match the last six accepted nibbles that filled it. Length stays at most 64, partial reflects an unfinished word, and reset discards the old image. The first induction attempt could start with the real and reference loaders at different positions within a partial word. The corrected harness observes the two existing staging registers in the verification model and asserts their correspondence. This strengthens the proof without changing the chip or assuming the correspondence.

The proofs do not cover the complete top-level asynchronous interface, protocol compliance, or termination of arbitrary loops. Hardware timeout boundary tests complement the first-sample proof. A separate longer 12-step bounded run was interrupted for runtime. The five-step base plus induction completed, which establishes the listed properties for arbitrary depth under the stated assumptions.

## Limits and author disclosure

No FPGA, board, silicon or oscilloscope measurements were used. Gate tests use functional models without SDF timing. Static timing covers the macro with template constraints. It excludes the full chip mux, board wiring and analog setup. Simulation cannot establish a metastability failure rate. The SPI examples implement the controller role. I²C covers one addressed byte per transaction without repeated START, multi-controller arbitration or target mode. A WAIT lasts at most 81.92 µs at 50 MHz. There is no queue for continuous unattended streaming.

OpenAI Codex assisted substantially with the rules review, architecture and instruction design, Verilog, assembler, programs, testbench, formal checks, native tool setup, running and interpreting the experiments, and drafting this documentation. The project uses the Apache-2.0 IHP template. No PyroCore RTL was reused. The automated evidence is reproducible. Personal design review and hardware validation remain separate tasks for the entrant.
