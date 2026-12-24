# Scope and decision log

## Build order

1. Check the current rules and reproduce the IHP template on the Mac. Choose the smallest engine with room for complete, self-contained transactions.
2. Load an 8N1 UART transmitter through real pins, prove bit boundaries, then measure the mapped design. Keep 20 ns as a target until routed timing is available.
3. Freeze the core interface. Add SPI and I²C as software only. Exercise the physical flow on the same RTL.
4. Add independent pin monitors, negative controls, bounded assertions and a second use for the wait timer. Check the same external interface after synthesis and routing.
5. Record results, uncertainties and reproduction steps. Keep release and the entry form under the author's control.

## Decisions on 25 December 2026 (IST)

| Candidate | Timing and programming | Area and risk |
|---|---|---|
| RP2040 PIO style | Four state machines per block share 32 instruction slots. Shifters, delays and side-set make clocked transfers dense. | Concurrent streams are valuable. Replicated state, FIFO arbitration and shared-memory access cost verification effort. |
| TI PRU style | A 32-bit register machine gives direct GPIO via R30/R31 and general arithmetic. Instruction counting works well for local register operations. | Most flexible for computation. Wide register files and program storage buy little for an initial byte stream. |
| Raw edge list | Store pin values at exact times. Easy to plot. | Expands every bit. Cannot independently react to a stalled peripheral without a sequencer. |
| Selected single sequencer | One pin action per issue, explicit duration, byte registers, counted branches, synchronized waits and a measured-latency branch. | No parallel engines or general ALU. A 64 × 24 flop store is easy to simulate and avoids macro integration. Check cost with the actual PDK. |

The main experiment is to make time observable to software. A wait can both synchronize to a pin and measure a pulse. The next instruction can choose a path from the measurement. This can be tested with a threshold sweep, even without a board. A deliberately stuck pin should release the bus and leave the program counter at the failing instruction.

Prioritize real programs and reliable sign-off over adding more engines. Revisit SRAM, concurrency or wider storage only after measuring the baseline. USB and Ethernet are outside this milestone.

References: [RP2040 SDK, chapter 3](https://datasheets.raspberrypi.com/pico/sdk/pico_c_sdk.pdf), [TI PRU building blocks](https://software-dl.ti.com/public/hpmp/sitara/building_blocks_for_pru_dev_summary/presentation_content/external_files/Building%20Blocks%20for%20PRU%20Development%20Slides.pdf), [Jane Street FAQ](https://blog.janestreet.com/protocol-emulator-asic-competition/), [Tiny Tapeout brief](https://www.tinytapeout.com/competitions/jane-street-tt-protocol-emulator/).

## Implementation record

- [x] Adopt the main-branch IHP template, validate the 8×4 pin interface and keep the default 20 ns configuration.
- [x] Implement the host, store and execution modules. Run the UART test with four payloads before expanding firmware. Save RTL checkpoint 820bf51.
- [x] Map on the competition PDK. The 180,289 µm² result justified keeping the flop store. Fix a macOS SDC report output issue in the disposable tool installation.
- [x] Freeze the hardware. Add SPI and I²C by editing firmware and tests only. Check open-drain enables, ACKs, clock stretching and failure handling.
- [x] Check signed timing margins and area after routing. Leave the single execution thread intact. The spare area would allow further experiments, but a second thread would also need pin ownership and arbitration rules.
- [x] Use the spare instruction space for a pulse classifier and a program that chooses between two UART rates. Run all nine tests across RTL, mapped and routed netlists.
- [x] Run the two formal harnesses and three negative controls. Publish no files or remote branches.
- [x] Complete hardening, compare packaged files against TT precheck, and rerun the packaged gate netlist. Keep the verified layout and record the clock root fanout marker.
- [ ] Review the [entry checklist](checklist.md) before any public release.
