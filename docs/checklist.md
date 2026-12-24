# Entry checklist · 25 December 2026

[Jane Street announcement and FAQ](https://blog.janestreet.com/protocol-emulator-asic-competition/) · [Tiny Tapeout competition page](https://www.tinytapeout.com/competitions/jane-street-tt-protocol-emulator/) · [IHP Verilog template](https://github.com/TinyTapeout/ttihp-verilog-template)

**Deadline** is 18 January 2027 at 23:59 AoE, equivalent to 19 January 2027 at 17:29 IST. Solo participation is permitted. Each team submits one entry. Fabrication is aimed at the March 2027 shuttle and depends on foundry scheduling.

## Design and reproducibility

- [x] General-purpose, reprogrammable after fabrication. Writable instruction sequence, data loading, pin changes, timed capture and control flow.
- [x] IHP 130 nm CMOS5L, template main branch, 8×4 slot in info.yaml. No SRAM macros, custom SDC, analog pads or custom power grid. The design uses the 1.2 V core library and Metal4 routing limit.
- [x] Eight dedicated inputs and outputs each, eight bidirectional pins, clock, reset and TT enable. Explicit synchronous reset, output enables and a documented reload procedure.
- [x] 50 MHz chosen by the design, timing checked after routing. No prescribed minimum frequency. Demo board estimates for pad delay and maximum output rate are not measurements of this design.
- [x] Original RTL, Python assembler, example sources, instructions for loading programs and reproducing tests.
- [x] UART, SPI and I²C demonstrated in simulation. The rules do not require simultaneous execution, both roles or specific speeds. No advanced protocol is required.
- [x] Architecture diagram, reference manual, worked examples, verification approach and explicit AI assistance disclosure.
- [x] External pull-ups and pin assignments documented. No new board is required for verification.
- [x] Apache-2.0 license and template attribution included.
- [x] Local functional gate simulation, strongly recommended by the organizers.
- [x] Local synthesis, placement, routing, clock tree, parasitic extraction and post-route STA.
- [x] Full native LibreLane 3.1.0 run completed with the TT 8×4 configuration. [Antenna, Magic DRC and layout versus schematic passed](../reports/manufacturability.rpt).
- [x] [Tiny Tapeout precheck](../reports/precheck.md) passed all ten applicable checks, including KLayout CMOS5L DRC. The prechecked GDS, LEF and netlist match the local package byte for byte.
- [x] Tiny Tapeout documentation check passed. Local datasheet source is included. The optional actions PDF render has not run.

## Release decisions

- [ ] Review the single clock-buffer fanout marker in the [physical report](../reports/README.md). It did not fail the flow. Any physical revision needs fresh timing, precheck and gate simulation.

- [ ] Entrant reviews the design, confirms the name ANKITRA-J, license, team details and disclosure. A video, FPGA demonstration and additional protocols are optional.
- [ ] Confirm access to the final entry form. Jane Street says it was emailed to sign-ups. Use the sign-up link or organizer contact on the official page if needed.
- [ ] With explicit approval, publish a single public repository containing the source, tests, documentation, toolchain and examples. There is currently no remote.
- [ ] Run or link the qualifying TT GDS and precheck for the released revision and confirm the public artifacts. If Actions reaches its six-hour cap, follow the FAQ's latest ttihp27a custom GDS procedure. The rules require the passing TT flow. A separate cloud rerun is a reviewer convenience.
- [ ] With explicit approval, submit the repository link through the final form before the deadline. No entry has been submitted.
