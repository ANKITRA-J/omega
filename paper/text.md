# Timing and fault containment in programmable I/O
@ reports/final-checks.json reports/board/README.md reports/board_links/evidence.sha256 reports/board_60mhz/evidence.sha256 reports/competition/concurrency.log formal/bounds/results.txt reports/competition/priority3/summary.log reports/extensions/concurrent.txt reports/board_60mhz/pi3-veto-60mhz.jsonl

## Abstract

Omega is a four-engine programmable I/O processor. Its filled ASIC layout met 60.0 MHz at three extracted corners with ±5% timing derating. On an Arty A7-35T at 60.0 MHz, all 182 records across five workloads met the test criteria. In six fault trials the guard blocked an illegal drive while two other transfers delivered their expected payloads.

Formal proofs establish release on the deciding edge and queue isolation under equal traffic to the protected destination. Of 2,873 selected mutations, tests detected 2,725 and proofs classified 148 as equivalent under stated assumptions, leaving zero unexplained survivors. In eight paired RTL simulations, HDLC, MIL-STD-1553B and SWD ran together while a fourth engine violated pin ownership. All eight pins matched the control on every cycle.

The board tests used physical UART and host SPI, a single-ended CAN return and FPGA peers for USB, Ethernet and the concurrent I2C and SPI transfers. Strict device LVS and the VPWR check failed, and IR drop remains unverified.

## 1   Introduction

Consider a sensor that sends a byte at an initially unknown rate. A controller must relay it over a second interface while another peripheral answers a query. If a fourth program drives high on an open-drain line, restarting the chip can lose both transactions. The design question is where to stop the bad action and what evidence can show that the other transfers survived.

|148 356
|Question|Test in this report|
|When is a drive blocked?|Prove the output register update at the deciding clock edge.|
|Does useful work continue?|Compare every unaffected pin with a control and decode the returned bytes.|
|What leaves the FPGA?|Identify the physical wire, the stimulus source and the observer for each workload.|

The host loads a two-engine CAN receiver or a four-engine USB responder into the same instruction memories. The core stays fixed. FPGA wrappers provide the clock, adapt the memories and connect each test peer. We report FPGA timing separately from ASIC timing.

# 2   Related work and fault model
@ docs/architecture.md src/guard.v src/fabric.v verification/bench/containment.py formal/bounds/README.md reports/competition/links.log

## 2.1   Programmable interfaces

The RP2040 gives four state machines in each PIO block a common instruction memory [1]. The XS3 architecture provides timed port transfers and a way to retrieve an input timestamp [2]. Both approaches help software place an operation at a predictable point in time. An independent schedule still leaves an ownership question when several programs can address the same pin.

Omega uses a separate instruction store per engine. A producer can pass a measured interval with a byte. A consumer can use that interval to time its own response. A shared guard checks the resulting output requests against rules installed before the programs start. This report evaluates that combination. We have no matched area, power or throughput measurements for the other architectures.

One cost of flexibility is instruction space. In the 60 MHz simulation suite the continuous CAN receiver uses 98 and 128 words on two engines. The ARP responder occupies 194, 148, 158 and 211 words across all four. ARP fits in the available stores but leaves no idle engine for an unrelated task.

## 2.2   Trusted configuration and possible faults

The host sets ownership and timing limits, loads the programs and seals the configuration. We assume the host assigns each protected output to its intended owner. A program can still request a forbidden action. A peer can delay a response or send malformed input. The guard sees digital decisions, so a physical short circuit or an analog rise time lies outside this model.

|137 367
|Source of a change|How it can reach another lane|
|Faulty output request|The guard can deny the request and release the requesting lane's outputs.|
|Shared destination|Another writer can consume queue space or change the next arbitration decision.|
|Missing input|A consumer that waits for the failed lane can stall or time out.|
|Host or policy action|Reset, abort or a policy row with several lanes selected can interrupt several transfers.|

## 2.3   A testable isolation claim

Consider two executions that differ in one offending instruction. Keep the clock, host actions, other programs and stimuli fixed. For an unrelated output, compare both its value and its enable after each clock. This is the paired experiment in Section 6. Section 7 gives the additional assumptions needed to extend the argument to a queue. Even perfect pin isolation cannot deliver a token that the failed producer never sent.

# 3   Architecture and event paths
@ src/project.v src/engine.v src/fabric.v src/codec.v src/guard.v docs/architecture.md

!architecture Figure 1. The host loads four instruction stores and sets the rules. Each drive request passes through the guard. Queues carry data between engines. The trace records selected events and faults.

## 3.1   Private execution state

Four engines use the same rising clock edge. Each has a program counter, a private single-port SRAM, byte registers and counters for measuring and scheduling time. A stalled engine retains the pending instruction. Independent fetch paths let the other engines issue instructions without competing for a program memory port.

Four stores of 256 instructions at 16 bits each occupy 16,384 bits. The circular trace holds 512 words of 32 bits, also 16,384 bits. Together the five arrays hold 4 KiB. This count excludes registers and queue storage. Two configurable codecs assist with operations such as CRC updates, bit stuffing and two-phase output.

## 3.2   A token carries the timing measurement

Each destination has a four-entry FIFO with rotating priority among writers. A token contains a three-bit kind, five flags, a 16-bit elapsed interval and an eight-bit value. The 16 queue positions hold 512 data bits. Space at an idle destination cannot absorb a fifth token for a busy one.

A writer sees credit based on occupancy at the start of the cycle. If a full queue loses one entry to a read, a waiting writer can use that space on a later cycle. Likewise a write into an empty queue cannot satisfy a read on the same edge. Both cases matter when the consumer schedules a pin transition relative to a received event.

## 3.3   Pin observations

Two registers synchronize external levels. Four internal selectors also expose the registered drive values of P0 through P3, irrespective of enable. A released bidirectional pin can read high through a pull-up. To distinguish that state from active drive, the tests retain the enable separately. The six dedicated protocol outputs return to logic zero on release. Only the eight bidirectional pins can enter a high-impedance state.

# 4   Programming and timing semantics
@ spec/interval.yaml tools/omega.py src/host.v src/engine.v docs/architecture.md verification/priority3/timeout.sv reports/competition/priority3/timeout.log

## 4.1   Loading a program

The host uses mode 0 SPI and sends 48 bits most significant first. Four command bits, a two-bit engine number and a ten-bit index precede 32 data bits. The reply carries the signature 0x4F4D and the previous result. A read therefore needs a second transaction to clock out its answer.

The loader accepts sequential instruction addresses within each engine. It commits a valid frame when chip select rises. Before RUN, the host supplies a CRC-32/MPEG-2 over the ordered code and configuration frames. A bad CRC, illegal write or malformed frame latches a loader error. This checks the incoming stream. It neither reads SRAM back nor authenticates the sender.

|120 384
|Operation|Timing rule|
|PIN, IN, OUT|The encoded duration includes issue. A duration of 40 holds the operation for 40 clocks.|
|WAIT, SEEK|The engine checks the selected input on eligible cycles. A divider sets the time unit for interval and timeout accounting. SEEK preserves the earlier measurement.|
|MARK, SCALE|Set a measurement origin or select a power-of-two time unit.|
|ANCHOR, TICK|Start an epoch or wait for a deadline. A late TICK faults.|
|PUT, GET|A grant on the last eligible attempt succeeds. Refusal on blocked attempt 65,536 faults. Paused cycles without a step do not consume attempts.|
|IF, LOOP|A taken transfer adds two fetch clocks to the issue clock.|

Conditional branches encode seven address bits. A jump can reach any of the 256 words. A distant conditional target may require a nearby branch and a second jump. The assembler checks the address fields, but the program still has to budget the extra clocks.

## 4.2   A worked timing budget

At 60 MHz, a 500 kbit/s CAN bit occupies 120 cycles. At 36 MHz the same bit occupies 72. Sampling at the midpoint leaves roughly 60 or 36 cycles, respectively, to decide what to drive at the next boundary.

For a different example, a program that delays 40 clocks and then takes a branch spends 43 clocks between samples. Nine repetitions shift the final sample 27 clocks past its intended phase. Section 9 traces a grading error to this exact difference.

# 5   Hardware-enforced containment
@ src/guard.v src/project.v src/engine.v formal/bounds/edge.sv formal/bounds/results.txt formal/temporal.sv

## 5.1   The deciding edge

The host assigns an owner, mode and timing fields to each of 14 selectors. For each engine, the guard evaluates its requested action and the current duration counters. A veto takes priority over all writes to selectors belonging to that engine. An output owned by another engine follows its own update rule.

|56 158 290
|Code|Cause|Effect or test condition|
|1|Ownership or mode|A request targeting an unavailable selector is denied.|
|2|Open-drain high|The owner attempted to source a high level on a line it may only pull low or release.|
|3|Excessive low time|An expired low interval can trigger a veto without another write. A timely release ends the interval.|
|4|Minimum active time|Changing a drive too soon can trigger release. A safety release takes priority over the minimum.|
|5|Turnaround|The owner attempted to resume driving before the required idle time.|
|6|Policy abort|A matching rule can stop several engines through its mask.|

## 5.2   What the proof establishes

Suppose an engine owns a pin that is enabled just before edge n. If the guard has decided to veto that engine at n, the pin's registered drive and enable are both zero immediately after n. There is no further enabled cycle. In a transition model this update takes one step. A reachable enabled starting state makes the bound exact.

Yosys translates the guard RTL to a transition model. Z3 checks the initial states and the induction step for release. Six cover witnesses exercise the six causes with a second owner's pin still enabled. A separate two-execution proof fixes one owner's requests, actions, target, abort and release inputs. Under equal static rules, that owner's outputs, duration state and veto remain equal as other engines vary.

## 5.3   How to read the recorder

In a fault record, bits 31–28 identify the cause, 27–26 select the engine and 25–18 give the instruction address. The host reads relative to the ring's next write pointer. Wrap alone does not indicate a fault. Trigger detection, synchronization and instruction execution can precede the guard decision. Interrupt and board counter measurements therefore have different time origins from the bound above.

# 6   Translation under a concurrent fault
@ tools/multibus.py firmware/autobaud.asm firmware/uart_i2c.asm verification/bench/concurrency.py reports/competition/concurrent.csv reports/competition/concurrency.log reports/competition/stream.log

!workload Figure 2. RTL simulation at 97 clocks per UART bit. P7 is enabled low for eight samples. Its enable falls at sample 2,197 as IRQ rises. The SPI select remains active. The horizontal axis counts core clocks. SPI select is active low.

## 6.1   What the control holds fixed

E0 measures a training pulse, samples a UART byte and passes it to E1. E1 writes the byte to I2C address 0x52 and waits out clock stretching. E2 answers an SPI controller. E3 waits for both transfers to start, pulls P7 low, then attempts to drive it high. Its open-drain rule forbids that action. The control releases P7 at the same instruction instead.

The bench uses four UART periods with both ACK and NACK from the I2C target. In all eight pairs the resolved levels, output values and enables on P0 through P6 agree every cycle. The check can detect a delayed edge even if the eventual bytes match. The CSV stores one representative run at changes of state.

|133 371
|Selected observation|Result in the illustrated run|
|I2C write|The target acknowledged the address octet 0xA4 and byte 0xC7.|
|SPI response|The controller read A5 C3 25 in hexadecimal.|
|Recorded event|0x2C100575 identifies cause 2, engine 3, instruction address 4.|

## 6.2   Longer transfers use a different program

In the UART-to-SPI burst test, two engines compute CRCs on the source and pin readback. The host chooses length at assembly time. Across lengths 1 through 256, the maximum instruction counts by engine were 75, 69, 58 and 61.

Thirty-five simulated bursts covered eight lengths. Four reached 256 bytes. One of those varied the bit width by up to six clocks around a nominal 120. The receiver relies on a usable training pulse. These trials give no general bound for drift within a frame.

# 7   Verification methods and proof boundaries
@ reports/competition/reference-timers.log reports/competition/fabric.log reports/competition/spi.log reports/competition/formal.log reports/formal.txt formal/bounds/fabric.py formal/bounds/results.txt verification/reference.py

## 7.1   What each test observes

The pin driver sends ordinary host frames and observes the RTL at rising edges. An interpreter checks individual engine state. A separate software scoreboard follows four queues. A cycle, a program and a transaction are different units, so the table keeps their counts separate.

|109 155 240
|Campaign|Scale|Comparison|
|Instruction model|10,049 programs and 3,223,000 cycles|33 operations across 10,000 seeded and 49 directed programs. One engine with fixed inputs and ready queues.|
|Queue model|100,005 cycles, 16 routes|Grants, occupancy and each valid head. The model counted 72,306 stalls at full queues.|
|SPI mode 0|100,000 selections, 800,000 bits each way|Five clock half-periods in 30,547,008 cycles. A separate missing-clock case checked release.|
|Policy and codec|Base, induction and cover runs|Selected policy transitions, CRC updates and codec start and kill behavior.|

The fabric accepted 133,758 tokens. Consumers received 133,352 and resets discarded the remaining 406. The scoreboard ignores data on an invalid head. This avoids assigning meaning to uninitialized storage.

## 7.2   Conditional independence of a queue

For each destination, compare two executions after reset. Each sender must present the same request to that destination and the same word when requesting it. Pop decisions must also agree. Other traffic may differ. The relation compares read and write pointers, occupancy, rotating priority and the contents of occupied entries.

The Yosys and Z3 checks use the transition function extracted from the RTL. They establish the relation at reset and preserve it for one arbitrary step, including the destination's observable behavior. A witness allows traffic elsewhere to differ. Removing the equal-traffic premise permits a counterexample. A consumer that never makes space admits no unconditional delivery deadline.

## 7.3   Shared assumptions

Agents assisted with the design, models and checkers. A shared interpretation error could survive comparisons between them. We therefore report broken controls and a case where the grading method itself failed. No unaffiliated laboratory replicated the experiments for this report.

# 8   Mutation testing and checker controls
@ reports/competition/priority3/summary.log reports/competition/priority3/equivalence.csv reports/competition/priority3/module-equivalence.csv reports/competition/priority3/README.md reports/meta-check.txt verification/meta_check.py verification/priority3/results.py

## 8.1   Where the tests missed changes

Hardware mutation testing can use a formal comparison to decide whether a test could observe a change. MCY applies this principle to netlist mutations [3]. Our campaign changed selected Verilog assignments and expressions in temporary copies. A test detected a variant if it exposed a discrepancy in checked state or output. Different mutation operators prevent a direct comparison of module quality.

|119 83 86 113 103
|Module|Variants|Detected|Equivalent|Unresolved|
|Engine|2,002|1,959|43|0|
|Guard|94|93|1|0|
|Fabric|93|93|0|0|
|Codec|217|200|17|0|
|Host|467|380|87|0|
|Total|2,873|2,725|148|0|

The first engine suite detected 1,673 variants and left 329. Directed tests caught another 286. They reached high instruction addresses, paused a deadline close to counter wrap and supplied queue credit on the last eligible attempt. The final 43 engine survivors went to formal comparison.

## 8.2   Why 148 variants survived simulation

Each proof reconstructs a change by digest and drives two instances from common symbolic inputs. It checks the initial relation and whether one arbitrary step preserves that relation and equal observable outputs. The proof scripts also check that the assumptions admit a solution.

The guard comparison fixes the rules. The engines share the initial values of storage that reset leaves unspecified. For the codec, inactive phase data can differ until the next launch overwrites it. The host comparison permits stale shift data during deselection. Under the recorded assumptions, all 148 undetected variants were equivalent. This finding covers the selected changes only.

## 8.3   Would an always-passing checker escape?

Eight isolated probes replaced one check at a time with unconditional acceptance. Each baseline had to run correctly first. Outer tests exposed all eight substitutions, including a false metal match and acceptance of negative hold slack. The physical probes use small fixtures. Passing these controls does not validate every decision made by the physical flow.

# 9   Blind-30 and the timing reference
@ reports/blind30/raw_summary.csv reports/blind30/comparison.jsonl reports/blind30/spec_audit/summary.csv reports/blind30/spec_audit/controls.jsonl reports/blind30/README.md reports/blind30/attempt1/manifest.sha256 verification/blind30/spec_audit.py

## 9.1   Two questions, one set of replies

An examiner agent wrote 30 synthetic interface briefs and withheld the reference programs and input vectors. An implementation agent received the public briefs and supplied firmware and configuration for the frozen processor. The replies were hashed before disclosure. The original scorer tested their output edges against windows derived from the reference programs.

|151 116 237
|Procedure|Outcome|Interpretation|
|Original sealed run|15/30 tasks and 89/123 cases|The submitted programs matched every scoring window on half of the tasks.|
|Audit after disclosure|30/30 tasks and 123/123 cases|The same replies met the public contracts under the audit's stated timing conventions.|
|Negative controls|39/39 rejected|Each deliberate program change failed at least one check in the second evaluation.|

## 9.2   Reconstructing three discrepancies

In b08 the reference sampled each Manchester half-bit after a 40-clock delay and a three-clock taken branch. Sampling every 43 clocks added 27 clocks over nine intervals. The reference rejected the intended command and accepted a different one. The submitted program used a 39-clock delay and a one-clock fall-through comparison to sample every 40 clocks on the matching path.

In b13 both programs returned the nibbles A, 3, F and 0. An initial manual interpretation reversed the bit order incorrectly. The sealed failure had a different cause. One edge appeared at clock 272. The scoring window began at 275, even though the public brief allowed a wider tolerance.

In b19 the brief left the absolute reply start unspecified. The later audit centered its stop sample using the measured period, subject to a 40-clock lower bound. At a 64-clock period that bound moves the sample from 32 to 40 clocks. Another choice of time origin can change the verdict.

## 9.3   What the revised grade supports

The second check decodes payloads, timing and required silence. It checks output release, dedicated outputs and final status. It supports the ability to program these specific tasks under disclosed interpretations. It cannot restore the secrecy of the vectors or establish performance on an independent future exam. The original score remains 15/30. A repeat study could publish the tolerances before collecting replies and use a separate team to administer the test.

# 10   Physical implementation
@ reports/final-checks.json reports/final-metal.txt reports/final-boundary.txt reports/final-precheck.xml reports/final-layout.png NOTICE src/config.json

!layout Figure 3. Filled layout of the 8 × 4 tile design. Four program memories and one trace memory are part of this checkpoint. The Arty measurement wrappers are separate FPGA logic.

## 10.1   One physical checkpoint

Omega targets IHP SG13CMOS5L. The project records hashes of the layout, netlists, parasitics and delay files together. The firmware experiments use the frozen core at 554737d. We did not change its physical implementation for each protocol.

$ Filled GDS   SHA-256
70f155b9db61f9bfaaff4f85eb8ef000f6ba2a178b6bdfa9de901a5ba5338ce2

|138 366
|Check|Result on the filled design|
|Routing and antenna|Zero final routing markers and zero antenna violations after fill.|
|Shuttle precheck|All ten checks passed.|
|Metal connectivity|45,078 nets and 45,078 clusters across 322,307 probes. No unresolved point, split net or shared cluster.|
|Boundary LVS|57 circuits matched with SRAM interiors excluded. Swapping two address wires on the first instruction memory broke the match.|

## 10.2   Scope and attribution

The project adapted the power-grid plugin and stripe extension from Tiny Tapeout's SRAM example, which credits Ken Pettit [4]. Omega uses a five-memory floorplan. The comparison above checks their connections at the boundary. The strict device comparison includes their interiors and failed. Section 11 separates that result from routing and timing.

# 11   Extracted timing and open checks
@ reports/extracted.csv reports/final-checks.json reports/board/sta_derate_check/README.md reports/competition/timed.log reports/sram-controls.json reports/power-warnings.log reports/final-lvs.json reports/board/sta_derate_check/check_fast.tcl docs/ci-replay.md

## 11.1   Three corners at 16.666 ns

The final static timing analysis uses nominal extracted parasitics at three voltage, temperature and process corners. The constraints already include early and late derates of 0.95 and 1.05 with 0.250 ns uncertainty for both setup and hold. The final column is a sensitivity check. It reduces hold uncertainty alone to 0.100 ns.

|176 101 102 125
|Corner|Setup (ns)|Hold (ns)|Hold, relaxed (ns)|
|Slow, 1.08 V, 125 °C|+1.206608|+0.420016|+0.570016|
|Typical, 1.20 V, 25 °C|+5.986198|+0.172049|+0.322049|
|Fast, 1.32 V, -40 °C|+8.527636|+0.016895|+0.166895|

All three baseline rows have zero setup, hold, slew, capacitance and fanout violations. The smallest hold margin is 16.895 ps. Relaxing uncertainty adds 150 ps on paper without changing the circuit. The archived OpenSTA summary reports agreement to six decimal places and zero maximum-slew warnings. The fast script's last command failed after the values printed. The archive retains the scripts and summary without the console transcripts.

The first route had 2,732 setup violations at the slow corner. Worst slack was -7.405454 ns. The final slack improved by 8.612062 ns across several implementation changes. The records do not isolate the contribution of any one change.

The gate-level replay exercised one SPI mode 0 scenario. It checked 257 frames and 256 previous-byte responses at each extracted corner. It gives no gate-level coverage of the later CAN, USB or Ethernet programs.

## 11.2   Two unresolved failures

VGND passed and VPWR failed. The union of 134 Magic overlaps matched all 49 OpenROAD regions (842.6628 µm²) with zero area difference. The stripes cross Metal4 obstructions between supply pins but no SRAM Metal4 drawing. Trimming only those obstructions in a copy allowed a nominal 23.822 mW static model to run. It estimated a maximum 0.244 mV supply drop and 0.236 mV ground rise. IR drop remains unverified on the original design.

Strict device LVS failed at a resistor class in RSC_IHPSG13_CDLYX1_DUMMY. Mapping the classes in a copy matched that cell and detected a rewired terminal. Both SRAMs still fail. Metal2 and Metal3 array segments measure 0.20 µm in layout versus 0.26 µm in the schematic. The four cells present only in the reference hierarchy are instantiated. Their local transistor patterns agree after flattening. IHP issue 239 concerns a different process, SG13G2 [5].

# 12   FPGA timing and evidence provenance
@ reports/board_60mhz/README.md reports/board_60mhz/evidence.sha256 reports/board_60mhz/bitstreams.sha256 reports/board_links/evidence.sha256 reports/board/README.md reports/competition/arty-bus.json reports/arty-link.json fpga/arty_clock.v src/project.v reports/board_60mhz/xdc/arty_bus.xdc reports/board_60mhz/xdc/arty_peer.xdc reports/board_60mhz/wrappers/arty_bus_60.v reports/board_60mhz/wrappers/build_60.tcl reports/board_60mhz/wrappers/build_60b.tcl

## 12.1   Six implementations on one FPGA type

The Arty A7-35T on pi3 uses an XC7A35T-CSG324-1. The wrappers map ASIC memories to FPGA storage. The openXC7 experiments used 25 MHz for link and veto and 36 MHz for CAN, ARP and USB. The earlier router warned of incomplete clock-delay modeling.

All five live workloads in the Vivado campaign ran at the same 60.0 MHz setting. The PLL multiplies the 100 MHz input by nine and divides by 15. Vivado 2026.1 Enterprise ran under a 60-day evaluation license. The table gives frequency estimates, post-route setup and hold margins, and counts of ports without external delays (inputs / outputs).

|65 110 104 76 70 79
|Wrapper|openXC7 est. (MHz)|Vivado est. (MHz)|Setup (ns)|Hold (ns)|I/O counts|
|Bus|47.83|60.08|+0.021|+0.036|7 / 9|
|Link|50.05|60.50|+0.138|+0.015|10 / 9|
|CAN|48.89|60.63|+0.174|+0.061|8 / 7|
|Veto|44.42|61.37|+0.372|+0.024|6 / 5|
|ARP|41.99|61.81|+0.487|+0.021|5 / 5|
|USB|41.77|62.21|+0.591|+0.024|5 / 5|

The Vivado estimates use the reciprocal of the clock period less setup slack. For USB, +0.591 ns implies a 62.21 MHz ceiling for this implementation. The bus wrapper has timing results only because JD was unconnected on pi3.

## 12.2   Internal timing and the board boundary

All six builds met setup and hold constraints. Each check_timing report returned zero for no_clock, constant_clock, pulse_width_clock, unconstrained_internal_endpoints, loops and latch_loops. The reports also show zero multiple-clock, generated-clock and partial-delay findings.

The XDC files constrain the source clock. They omit board delays for Pmod signals, the A9 UART input and LEDs where present. Omega samples external data and host inputs through two flip-flops. Some wrapper enables also use raw arm or chip-select signals. Connector setup and hold remain outside the timing model.

The archive records all six full SHA-256 digests in reports/board_60mhz/bitstreams.sha256. Each digest identifies an external bitstream of about 2.1 MB. The binaries stay outside Git.

# 13   UART rate boundary
@ reports/board_60mhz/pi3-link-60mhz.jsonl reports/board/evidence.sha256 reports/board_60mhz/scripts/pi3_link_60.py reports/board_60mhz/wrappers/arty_link_60.v verification/board_audit.py tools/stream.py tools/demo.py

!uart Figure 4. Requested UART rates on the 60 MHz build. The sweep changes from a valid transfer at 1.260 Mbaud to rejection at 1.275 Mbaud. The vertical marker gives the programmed limit.

## 13.1   Where the checks run

The Pi sent host commands over JA1–4 and serial data over the board's FT2232H UART [6]. Omega generated SPI on JD and sampled its own I/O buffers. No external SPI device acknowledged the data. The injection option flips a return sample at bit index 19. The checker expects a specific changed CRC for that input.

At 25 MHz the board accepted 1,309 eight-byte bursts and rejected 27. Records include both CRC fields for 1,306 accepts and 26 rejections. Four results retain status alone. The last accepted and first rejected rate requests were 520,000 and 525,000 baud.

At 60 MHz all 12 sweep requests through 1.25 Mbaud passed. For five higher requests the test allowed either valid CRCs or rejection with status 0x9BBD0050. One passed and four were rejected. Six patterns with and without injection at 1 Mbaud and a final transfer at 115,200 baud complete the 30 records.

## 13.2   Requested baud and wire timing

Two half-periods of at least 24 clocks imply a nominal limit of 60 MHz / 48 = 1.25 Mbaud. Divisor rounding alone does not explain the transition. The high-speed Linux driver path [7] rounds 96 MHz divided by requested baud to an integer. For the two boundary requests, divisors 76 and 75 imply about 1.263 and 1.280 Mbaud. Both exceed the limit. The actual driver settings and pulse widths are unknown. A scope trace of training and data would test this explanation.

# 14   A veto during two transfers
@ reports/board_60mhz/pi3-veto-60mhz.jsonl reports/board/pi3-concurrent-veto.jsonl reports/board_60mhz/wrappers/arty_veto_60.v reports/board_60mhz/scripts/pi3_veto_60.py verification/bench/containment.py reports/competition/evidence.sha256

!veto Figure 5. Each line ends at the first IRQ in a fault trial. The counter advances during I2C activity. The peer latched two activity flags at IRQ. It did not record the issue time of the offending instruction.

## 14.1   Six rates, three trials per rate

The 25 MHz board run covered four UART rates. At 60 MHz the Pi used six rates from 57,600 to 1,000,000 baud. Each group contains a clean case, a veto and a successful transfer after re-arming. The script disarms the wrapper between cases. The last transfer tests restart. The strongest evidence for containment comes from the bytes delivered during the fault itself.

The Pi drove host SPI and UART. The I2C target, SPI controller and P7 monitor shared the FPGA with Omega. At all six vetoes the peer recorded both transfers active. SPI returned A5 C3 25. I2C carried address octet A4 and the specified data byte. Both ACK samples were low. The longest recorded SCL rise-to-rise interval was 303 clocks.

## 14.2   Three timing origins

Each fault produced status 0x20000054 and trace 0x2C180613. The trace identifies cause 2, engine 3 and instruction address 6. The monitor saw no enabled high on P7. The IRQ counter read 82 each time.

A separate UART-to-SPI simulation compared 10,000 pairs over 120,871,301 cycles. Five causes had 2,000 pairs each. From an external trigger, IRQ took nine cycles in 8,000 pairs and twelve in 2,000. That interval includes firmware execution. The guard proof begins only when the decision is present at the output register. Neither interval can be inferred from the board counter.

# 15   CAN receive and acknowledgment
@ reports/board_60mhz/pi3-can-60mhz.jsonl reports/board_links/pi3-can-mode1.jsonl reports/board_links/pi3-can-mode1-sweep.jsonl reports/board_60mhz/wrappers/arty_can_60.v reports/board_60mhz/xdc/arty_can.xdc tools/can_rx.py reports/release-check.md

!can Figure 6. A high ACK mask requests a low bus level. Both return fields sample the same conductor. The steps join cell samples. The independent width counter locates the pulse edges more precisely.

## 15.1   A real conductor and one clock source

E2 sends a prepared base-format data frame. E0 removes stuffed bits and manages the sample schedule. E1 checks the format, data length and CRC-15 remainder. The firmware decides whether to acknowledge the frame using the rules for this subset of classical CAN [8].

The fixture combines the two logic levels before driving JA3. A conductor shared with Pi GPIO9 returns the signal on JB3 [6]. The Pi configures that GPIO as an input. Both monitor fields read this same return. For every sampled bit the observed level matched the sender bit AND the inverse of the ACK mask.

## 15.2   Timing and negative controls

At 500 kbit/s each bit lasts 2 µs. At 60 MHz all 16 ACKs began four clocks into the slot and lasted 120 clocks. The offset is 66.7 ns, or 3.3% of a bit, consistent with input synchronization and registered output latency. The pulse extended four clocks into the nominal delimiter, which sampled recessive. All 23 negative cases were silent, including 15 individual CRC-bit flips.

At 36 MHz all 16 ACKs began two clocks into the slot and lasted 72 clocks. All 26 negative cases were silent. For the illustrated frame at 36 MHz, simulation reported the first ACK at count 5,617 and the board at 5,618. The one-clock difference remains unexplained.

The shared clock and single-ended return leave differential transceivers, independent clocks, resynchronization, arbitration and error confinement untested.

# 16   Low-speed USB interrupt IN
@ reports/board_60mhz/pi3-usb-60mhz.jsonl reports/board_links/pi3-usb-ls.jsonl reports/board_60mhz/wrappers/arty_usb_peer_60.v reports/board_60mhz/scripts/pi3_usb_60.py tools/usb_in.py reports/competition/links.log

!usb Figure 7. Three responses from one preconfigured endpoint. Each row begins at its first response cell. J and K denote logic states and SE0 denotes both lines low. Timing counts below the plot cover all four images.

## 16.1   A bounded endpoint

The program starts with an address, an endpoint number and two reports. The generator compiles the complete expected IN token, including CRC5 and stuffed bits, into a sequence of comparisons. Two lanes drive the two output levels. A dispatcher selects the response, and a fourth lane watches for a handshake.

A missing or damaged ACK leaves the first report available. Once the host acknowledges DATA0, the endpoint offers DATA1. After the second acknowledgment it returns NAK. This tests a subset of interrupt transaction and retry behavior [9]. The endpoint recognizes one configured token.

## 16.2   What the peer returned

At each clock setting, four images produced 44 silent cases and 28 responses. The response counts were 12 DATA0, eight DATA1 and eight NAK. The Pi decoded the packed cells, removed stuffed bits and checked the complement in each packet identifier. With the decoder's shift convention, the data CRC leaves residue 0x800D.

At 1.5 Mb/s a cell lasts 40 clocks on the 60 MHz build. The peer measured 141 to 143 clocks from the end-of-packet SE0-to-J transition to a response. On the 36 MHz build the counts were 85 to 87. The records show no sampled glitches or cell alignment errors.

All of these cells traveled between Omega and a digital host in the same FPGA. The setup bypassed the USB physical interface. It did not test reset handling, descriptors, address assignment, host enumeration or an operating-system driver.

# 17   Ethernet address resolution
@ reports/board_60mhz/pi3-arp-60mhz-10mbps.jsonl reports/board_links/pi3-arp-36mhz.jsonl reports/board_60mhz/wrappers/arty_arp_peer_60.v reports/board_links/builds/arty_arp_peer_result.json reports/board_60mhz/timing/arty_arp_timing_setup.rpt tools/arp10.py reports/competition/links.log verification/bench/links.py

!arp Figure 8. The first request and reply for network A. The sender's addresses in the request become the target's addresses in the reply. The last four bytes are the frame check sequence in transmitted octet order.

## 17.1   Building a reply from the request

The receiver accepts a minimum-size broadcast request for an IPv4 address [10]. It saves the sender's hardware address locally and places the four sender IP octets in a queue. Other lanes check fields and coordinate transmission. The receive codec checks the incoming residue and the transmit program generates a new frame check sequence (FCS).

A record contains 72 octets. Eight are preamble and start delimiter, followed by a 64-octet MAC frame [11]. The checker recomputes the Ethernet CRC over the 60 octets from the destination address through padding. Each response occupied 576 bits or 3,456 clocks. The FPGA peer recorded a gap of 641 clocks. The RTL bench reported 640 using a different observation point. The measurements are reported separately.

## 17.2   Rate and coverage

For two MAC and IP address pairs, six requests elicited replies and 17 received none. The openXC7 build specifies 36 MHz (6 Mb/s) and the Vivado report specifies 60 MHz (10 Mb/s). Both use six clocks per bit. The byte-identical logs confirm that replies, drops and cycle counts stayed invariant at this ratio for all 23 cases. The build reports establish the clock settings. The logs contain no independent wire-rate measurement.

An FPGA peer presents aligned Manchester cells and a frame-valid signal. The program samples the second half of each cell. An XOR outside the core combines transmit data with its phase signal. This experiment leaves clock recovery, general Manchester validation, a physical Ethernet link and higher-layer networking untested.

# 18   Flexibility and remaining limits
@ reports/extensions/peers.txt reports/extensions/concurrent.txt reports/extensions/README.md reports/board_60mhz/evidence.sha256 reports/board_links/evidence.sha256 verification/bench/extra_concurrent.py BUGS.md

## 18.1   What the board totals count

On one Arty A7-35T the 36 MHz campaign recorded 137 cases across three workloads. The 60 MHz campaign below recorded 182 across five. Each row combines positive and negative cases. The UART sweep includes five points where the test accepted either of two outcomes. The total counts records satisfying the scripts, so it cannot estimate a field failure rate.

|126 51 152 175
|60 MHz workload|Cases|Recorded outcomes|Peer or observation point|
|UART to SPI|30|26 accepts, 4 rejections|Pi UART and FPGA pad readback|
|Concurrent veto|18|6 clean, 6 veto, 6 restart|Pi input, FPGA I2C and SPI peers|
|CAN base frame|39|16 ACKs, 23 silent|One off-chip logic-level return|
|USB interrupt IN|72|28 responses, 44 silent|Digital host in the FPGA|
|Ethernet ARP|23|6 replies, 17 drops|Digital peer in the FPGA|

## 18.2   Applying the same core to later tasks

Each program fits in one engine. These 269 RTL simulations cover the operations listed below. Board operation and full standards compliance remain untested for these programs.

|133 65 68 238
|RTL workload|Words|Sessions|Checks|
|HDLC framing [12]|127|104|Fixed-length frames, stuffing, FCS and abort|
|1553B terminal [13]|241|93|Two transmit commands, parity and response gap|
|SWD read [14]|126|72|Synthetic ID read, parity and one bounded retry|

The three programs also ran together. While E1 drove P7 low, E3 tried to force it high. Replacing the attempt with a no-op gave identical drive and enable samples on all eight pins for 8,680 clocks in each of eight pairs. The fault runs additionally produced the expected interrupt and trace. This tests an ownership violation, distinct from the open-drain violation in Section 14.

## 18.3   Conclusion

The guard can deny a drive while independent transfers finish. The proof identifies which inputs must remain equal, and the recorded payloads show what continued in these workloads. The next discriminating tests would introduce a separately clocked CAN node, USB enumeration and a physical Ethernet peer. ASIC release also depends on resolving the power grid and device comparison.

# 19   Feed latency, bring-up and SPI timing
@ reports/feed_bench/summary.log reports/feed_bench/README.md reports/tt_bringup/host.log reports/tt_bringup/README.md reports/tt_mux_timing/sweep.log reports/tt_mux_timing/README.md

Three additional zero-RTL-edit experiments evaluate deterministic response latency, pre-silicon carrier bring-up and host SPI pad timing on the frozen core at 554737d. None contributes to the physical Arty A7 totals in Section 18.

## 19.1   Synthetic feed-to-order micro-benchmark

Across E0–E3 (82, 106, 22 and 6 words), Omega parses 7-byte big-endian quotes, checks CRC-16/CCITT-FALSE, sequence order, type 0x51, side, price collar (128–191, qualifying 128–159) and size, and emits 2-byte replies on P3. Two Verilator runs at nominal 60 MHz replay 5,120 balanced quotes (seed 0x51a7, 512 per class) across 13,763,200 cycles. Halfway through the burst, E3 executes pin 3 low against P3 owned by E2 in the fault run or nop in the control run.

Both runs produced 1,024 matched responses with zero false, dropped or wrong outputs. Last-strobe latency stayed constant at 305 clocks (5,083.333 ns) with zero jitter (first-strobe: 2,945 clocks, 49,083.333 ns). The IRQ fired at cycle 6,897,733 inside an active reply (trace 0x1c1002ea, cause 1, E3, PC 4). Drive and enable samples matched everywhere; only uo[1] differed. An independent peer rejected 4/4 injected controls (unsolicited, missing, payload, glitch). This tests a synthetic digital stream in RTL simulation, not an exchange feed or NIC.

## 19.2   Pre-silicon bring-up and SPI delay budget

The standalone RP2040 MicroPython driver bringup/tt_host.py ran verbatim through a mocked machine.Pin shim against the Verilated core (60 clocks per modeled microsecond, uio pulled low, zero internal peeks). Over 28,946,520 clocks it passed signature 0x4f4d, bad CRC-32 rejection, four 255-word SRAM readbacks, Q0–Q3 credit retries, trace wrap (511 retained transitions), CRC-16 0x29b1, guard vetoes 1–6 and abort recovery, ending with pins released. Real carrier execution awaits fabricated silicon.

A three-corner SDF gate-level sweep (Icarus Verilog 13.0, 97,473 interconnect, 96 SRAM and 138,217 cell delays, period 16,666 ps, SCLK half-period 49,998 ps, closed master aperture -2,000/+1,000 ps) measured symmetric ui_in + uo_out round-trip delay across 41 points per corner:

|158 115 115 116
|Extracted corner|Last pass (ps)|First fail (ps)|Scope|
|nom_slow_1p08V_125C|7,682|7,683|SPI mode 0|
|nom_typ_1p20V_25C|9,410|9,411|SPI mode 0|
|nom_fast_1p32V_m40C|10,464|10,465|SPI mode 0|

These simulated margins cover host SPI mode 0 only. Icarus suppresses internal cell timing checks, so the testbench enforces the aperture externally. Bidirectional uio timing, CAN/USB/ARP gate-level timing, package parasitics and measured shuttle mux delays remain outside scope.

# 20   Reproduction and attribution
@ AI_USE.md NOTICE reports/board_60mhz/inputs/arp_cases.json reports/board_60mhz/inputs/can_cases_60.json reports/board_60mhz/inputs/link60_frames.json reports/board_60mhz/inputs/usb_cases_60.json reports/board_60mhz/inputs/veto60_frames.json reports/design.sha256 reports/competition/evidence.sha256 reports/blind30/evidence.sha256 reports/extensions/evidence.sha256 reports/feed_bench/evidence.sha256 reports/tt_bringup/evidence.sha256 reports/tt_mux_timing/evidence.sha256 docs/figures/pi3.py

## 20.1   Checking a local copy

The RTL and original sign-off summary are pinned to 554737d. The 25 MHz records entered at 150d8b2 and the 36 and 60 MHz records at 0696f2c. The figure code dates to f58524c. The guard and queue proofs are at 172ecfe and the later firmware comparisons at 3379fd4 and eb93fda. Commit 550ac78 restored the bitstream digests and test inputs.

From the repository root, first verify the files, then rebuild the report. Use Python 3.11 or later, ReportLab 4.4.10, pypdf and Make. The build is offline. Each footer identifies one supporting file by path and the first 16 hexadecimal digits of its SHA-256. The source lists the other files used on that page. The check compares the rendered document with a temporary rebuild and runs record-level checks. The claim index in paper/AUDIT.md explains which results come from raw captures and which depend on summaries.

$ git diff --exit-code 554737d -- src spec reports/final-checks.json
shasum -a 256 -c paper/sources.sha256
python3 docs/figures/pi3.py --check
make -C paper check

All five JSON files for the 60 MHz hardware scripts are in reports/board_60mhz/inputs/. The offline audit checks the digest entries, loader CRCs and recorded peer responses. Hardware replay requires matching external bitstreams and the board setup in docs/arty.md. Physical analysis requires the layout database and PDK. For simulation and proof runs see docs/competition.md and formal/bounds/README.md.

## 20.2   Development disclosure

I set the architecture, verification goals and release criteria. I co-authored the implementation with agents and reviewed failures and test results. Agents assisted with RTL, firmware, reference models, proofs, FPGA wrappers, board automation, analysis and writing. Separate agents took the examiner and implementation roles in Blind-30. I retained the original grade after reviewing the disagreement. The second audit used disclosed cases. The report has not undergone independent peer review.

## 20.3   Reused engineering work

The Tiny Tapeout template supplied the interface, workflow and test scaffold. The SRAM example supplied a starting point for power distribution, macro declarations and flow settings. The behavioral SRAM models come from IHP. The Arty pin assignments follow Digilent and the lab wiring guide [6]. NOTICE lists the revisions, credited contributors and licenses. The tests and their assumptions are documented alongside the recorded results.

# References
@ NOTICE AI_USE.md docs/links.md reports/board_60mhz/evidence.sha256

## Architecture and verification

[1] Raspberry Pi. RP2040 Datasheet, section 3.1, figure 38. PIO block diagram. | https://datasheets.raspberrypi.com/rp2040/rp2040-datasheet.pdf

[2] XMOS. The XMOS XS3 Architecture, section 15.7, The Port Timer, pp. 25–26. | https://www.xmos.com/download/The-XMOS-XS3-Architecture%286%29.pdf#page=25

[3] YosysHQ. Mutation Cover with Yosys, Writing the equivalence check. | https://yosyshq.readthedocs.io/projects/mcy/en/latest/eqsetup.html

## Implementation and instrumentation

[4] Tiny Tapeout B.V. CMOS5L SRAM example. See the power stripe extension and attribution. | https://github.com/TinyTapeout/ttihp-cmos5l-sram-example

[5] IHP Open PDK. SRAM macros failing LVS, issue 239, 2024. | https://github.com/IHP-GmbH/IHP-Open-PDK/issues/239

[6] FPGAs Online. Arty A7 wiring to a Raspberry Pi. UART and HAT tables, JA and JB pin 3. | https://docs.fpgas.online/en/latest/boards/arty-a7/setup/wiring.html

[7] Linux kernel contributors. FTDI serial driver, ftdi_sio.c, 2232H high-speed divisor routines. | https://codebrowser.dev/linux/linux/drivers/usb/serial/ftdi_sio.c.html#1167

## Protocol definitions

[8] Robert Bosch GmbH. CAN Specification, version 2.0, September 1991, Part A. Data frame, CRC and ACK fields, and bit stream coding. Archived copy. | https://www.newelec.co.za/wp-content/uploads/2017/05/CAN-specifications-v2_00.pdf

[9] USB Implementers Forum. Universal Serial Bus Specification, revision 2.0, April 2000. Chapter 7 and sections 8.3, 8.5.4 and 8.6 cover signaling, packets, interrupt transfers and retries. | https://www.usb.org/document-library/usb-20-specification

[10] D. C. Plummer. An Ethernet Address Resolution Protocol. RFC 826, November 1982. | https://www.rfc-editor.org/rfc/rfc826.html

[11] IEEE. IEEE Standard for Ethernet. IEEE Std 802.3-2022, clause 3, MAC frame format. | https://standards.ieee.org/ieee/802.3/10422/

[12] W. Simpson, ed. PPP in HDLC-like Framing. RFC 1662, July 1994, section 5 and appendix C. | https://www.rfc-editor.org/rfc/rfc1662.html

[13] US Department of Defense. MIL-STD-1553B, 21 September 1978. Word and message formats, section 4.3.3. NASA archive. | https://nepp.nasa.gov/docuploads/43745C0A-323E-4346-A434F4342178CD0E/MIL-STD-1553.pdf

[14] Arm. Debug Interface Architecture Specification, ADIv5.0 to ADIv5.2, IHI 0031G, section B4.2, SWD protocol operation. | https://documentation-service.arm.com/static/622222b2e6f58973271ebc21
