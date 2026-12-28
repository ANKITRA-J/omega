# Timing and fault containment in programmable I/O
@ reports/final-checks.json reports/board/README.md reports/board_links/evidence.sha256 reports/board_60mhz/evidence.sha256

## Abstract

A programmable peripheral must schedule transitions precisely even when a different program on the same device attempts an illegal output. Omega couples four independently scheduled instruction engines to per-destination token queues and a shared output guard. The guard can reject a drive request and release the offending engine's outputs while unrelated transfers continue. We examine the extent of this guarantee using paired simulations, mutation testing, component proofs, extracted timing and FPGA measurements.

The filled design meets the 16.666 ns internal timing target at three extracted corners. The minimum hold slack is 0.016895 ns. An Arty A7-35T running at 60 MHz produced 182 expected outcomes across five experiments. These include a single-ended CAN return through an external conductor, digital USB and Ethernet peers in the FPGA, and six vetoes observed during concurrent transfers. The full device comparison and positive supply grid check failed. IR drop remains unverified.

## 1   Introduction

Consider a receiver that measures an incoming symbol, sends a result to a second interface and accepts an unrelated query at the same time. A firmware bug on the remaining lane should neither drive a prohibited level nor force a global reset. This problem involves three separate decisions. The engine selects when to act, the interconnect determines when information arrives, and the guard determines whether the action reaches the pad.

|145 359
|Question|Observable used in this report|
|Can a program adapt?|Received period, transferred bytes and independent readback CRCs|
|Can a fault stay local?|Output enables, paired pin traces, IRQ position and frozen cause word|
|Can the circuit meet time?|Extracted setup and hold slack, FPGA timing and hardware counters|

The experiments use a single frozen core. Firmware and test wrappers vary by experiment. We separate the cost of implementing a protocol from the resources used by its measurement fixture. The reported FPGA clocks describe those specific combinations. Only the ASIC analysis uses the filled layout.

> The central result is a measured separation between a denied drive and continued work on other pins, subject to explicit ownership and traffic assumptions.

# 2   Related work and fault model
@ docs/architecture.md src/guard.v src/fabric.v verification/bench/containment.py

## 2.1   Programmable interfaces

RP2040 PIO provides a reference point for deterministic execution at the edge of a microcontroller. Each block has four state machines with instructions specialized for pin manipulation and data transfer [1]. This organization motivates a question about composition. When multiple programs can make progress in parallel, which observable properties survive a fault in just one of them?

Omega assigns instruction storage to individual lanes. A producer can communicate a measured interval as well as a byte. Static pin ownership is enforced between the instruction engines and output registers. The comparison here concerns architectural choices. No matched area, throughput or energy measurements of a different processor were collected.

Formal filtering of equivalent mutants has precedent in hardware verification. MCY generates netlist mutations and uses formal checks to distinguish observable changes [2]. Here the mutations affect selected source assignments. This changes the denominator, the kinds of defects that can appear and the constraints needed to interpret a surviving edit.

## 2.2   Protected resources and trust assumptions

The host chooses programs, ownership, modes, time limits and policy rows before execution. A sealed configuration is trusted for the duration of a run. A defective lane may request an unauthorized output, hold a line low too long or violate a minimum timing interval. An attached peer may stall, return malformed data or send a frame intended for another address.

|138 366
|Fault class|Boundary of the experiment|
|Local program error|Compare the driven value and enable at the guard, then inspect fault attribution.|
|Backpressure|A full destination queue may delay a producer. A consumer can observe missing data.|
|External traffic|The digital peer controls sampled input levels. Electrical stress is outside the model.|
|Host or shared policy|An authorized abort, reset or multi-lane policy action can stop multiple engines.|

## 2.3   What isolation means here

A comparison is meaningful only after specifying what stays fixed. Two trials can differ in the offending instruction while sharing clocks, traffic and the non-faulting programs. If a protected lane waits for a token from the faulty producer, its future schedule may change. Equal timing cannot be required across that dependency. The strongest claims in this report concern specific digital outputs under matched inputs, with global controls held equal.

# 3   Architecture and event paths
@ src/project.v src/engine.v src/fabric.v src/codec.v

!architecture Figure 1. Functional partition of the core. The upper row follows control and output decisions. The lower row lists shared services. Register and memory sizes refer to the design, excluding board-side peers.

## 3.1   Private execution state

Four lanes share one rising-edge clock. Each has a program counter, a private single-port instruction SRAM, byte registers and state for measuring and scheduling time. Four stores of 256 words by 16 bits require 16,384 bits. The circular trace adds 512 words by 32 bits, another 16,384 bits. Together these five arrays hold 4 KiB. This accounting excludes queue and register state.

A stall keeps the pending instruction available. Independent stores avoid an instruction memory arbitration step between lanes. The remaining dependencies include queue availability, explicitly assigned codec resources and sampling of other lanes' driven values. A design review must account for these dependencies when translating a schedule into a worst-case response time.

## 3.2   Events and communication

Each destination has a private four-entry FIFO and rotating priority among requesters. A token carries a three-bit kind, five flags, a 16-bit elapsed field and eight payload bits. The same data path can carry a byte with its timing context, an interval without a byte, or an event marker.

Credit follows registered occupancy. If a queue starts a cycle full, a concurrent pop creates space for a later grant. An empty queue does not satisfy a simultaneous read by forwarding a new write. These details matter at frame boundaries where a one-clock difference can move a sample.

The four queues provide 16 token positions, or 512 bits of data storage. A producer targeting a fifth occupied slot cannot use free entries at another destination. This is a deliberate trade between local backpressure and pooled storage.

## 3.3   The physical boundary

Two registers synchronize external levels before use. Internal selectors can separately read four registered drive values. An internal drive bit by itself says nothing about whether a pad is enabled. Our observers therefore record output enables explicitly wherever a claim depends on release. An external pull-up can restore a bus level after release without the core driving high.

# 4   Programming and timing semantics
@ spec/interval.yaml tools/omega.py src/host.v docs/architecture.md

## 4.1   Loading a bounded image

A host transaction contains 48 bits in SPI mode 0, most significant first. The high four bits encode a command. A two-bit lane and a ten-bit index address the object. The low 32 bits carry data. MISO supplies the signature 0x4F4D and a previous reply, so reading a result requires another transaction.

The host appends words at sequential indices, configures resources and seals the stream with CRC-32/MPEG-2. The receiver commits a valid write on selection release. A malformed transfer, forbidden write or incorrect digest latches an error. The check detects accidental corruption of a load. It provides no identity or authorization for the host.

|122 382
|Operation|Timing consequence|
|PIN, IN, OUT|A pin operation includes its programmed duration. A run length of 40 clocks consumes 40 clocks including issue.|
|WAIT, SEEK|A match is tested on core cycles. The sampling divider governs elapsed-time accounting and timeout progression.|
|MARK, SCALE|Establish a measurement origin or change the time unit by a power of two.|
|ANCHOR, TICK|Schedule against an epoch. Code between deadlines consumes part of the available interval.|
|PUT, GET|A blocked queue operation stalls the lane. The finite wait budget is 65,536 blocked clocks.|
|IF, LOOP|A taken branch incurs two additional refill clocks. Untaken and taken paths can have different costs.|

The 16-bit encoding also imposes a placement constraint. A conditional target occupies seven bits, whereas an unconditional jump can address the entire store. The assembler checks both the field width and the program extent. A long conditional path may require a local branch followed by a jump. Its extra cycles belong in the timing analysis.

## 4.2   A worked timing budget

At 60 MHz, a 500 kbit/s bit occupies 120 cycles. At 36 MHz it occupies 72. A point midway through the bit leaves roughly half a cell for a decision that must precede the next boundary. The cost of reading the sample, selecting a branch and issuing an output all draw from that same budget.

As a contrasting example, an intended 40-clock half-cell followed by an uncompensated three-clock taken control transfer lasts 43 clocks. Repeating the mistake nine times moves a reference edge by 27 clocks. Section 9 describes how that effect compromised a grading window. A correct time budget has to include the branch and its refill on each path.

# 5   Hardware-enforced containment
@ src/guard.v src/project.v src/engine.v reports/competition/concurrency.log

## 5.1   A decision before the output register

Each output selector has an owner, a mode and timing fields. A request contains a destination and an action. The guard checks each lane's request and the current duration state. It forms a veto per engine. At the clock edge a veto takes priority over a new drive on every output owned by that engine. An unrelated owner retains its own update rule.

|64 167 273
|Code|Condition|Observable consequence|
|1|Ownership or mode|A lane targeting an unavailable pad cannot update it.|
|2|Active high on open drain|The owner releases its outputs. An external pull-up may then supply a high level.|
|3|Excessive low interval|The guard can act even without a new write. A timely release ends the low condition.|
|4|Short active pulse|A prohibited early change can trigger release. Safety release has priority.|
|5|Turnaround|A new drive before the idle interval expires is denied.|
|6|Masked policy action|A matching rule may abort several lanes, depending on its configured mask.|

## 5.2   Attribution and timing

The hardware prioritizes a policy abort before local causes and orders local causes deterministically. A trace entry encodes cause, engine and instruction address in its upper fields. The host reads the most recent written word relative to the ring pointer. A wrapped ring can still contain a valid last event. The wrap indicator alone does not imply a fault.

A prohibited open-drain high request from E3 illustrates the boundary. An observer should see no enabled high output on the forbidden pin. The IRQ and trace then establish that the denial occurred for the intended reason. Observing a high voltage on a pulled-up line would not by itself distinguish active drive from release.

This distinction also limits what a guard can enforce. Its input is a digital request and its state describes prior drive decisions. It does not sense an external short circuit or guarantee a rise time on a capacitive bus.

## 5.3   Separate latency definitions

An input trigger may pass through synchronization, instruction execution and a branch before reaching the guard. A local veto and a later exception triggered by an engine halt also have different release semantics. We distinguish request-to-register timing, external-trigger-to-IRQ timing and the board peer's counter at IRQ. The three numbers answer different questions.

# 6   Translation under a concurrent fault
@ tools/multibus.py reports/competition/concurrent.csv reports/competition/concurrency.log reports/competition/stream.log

!workload Figure 2. Assignment of the four lanes in the concurrent demonstration. Only the UART receiver and the I2C controller form a data pipeline. The SPI target and the P7 test run alongside them.

## 6.1   What the comparison holds fixed

The first lane measures a training pulse and samples a byte. Another lane issues a write to target address 0x52. The target can stretch the clock. In the same run an SPI controller clocks the target while the fourth lane requests a prohibited drive. The paired control substitutes a benign instruction. All other inputs and the remaining programs stay the same.

The RTL comparison covers four UART periods and both target ACK decisions. The observer compares P0 through P6 on every cycle, including drive data and enable. A change-only CSV retains one representative trace. This is a stricter comparison than matching the final bytes, because it can detect a phase change later compensated before the end of a transaction.

|153 351
|Recorded case|Observation at a 97-clock UART period|
|Translation|Receiver obtained 0xC7. The I2C target accepted address and data.|
|Concurrent query|The three returned SPI bytes were A5, C3 and 25.|
|Fault attribution|IRQ at sample 2,197. The trace word 0x2C100575 identifies cause 2, E3 and program counter 4.|

## 6.2   A separate experiment for longer bursts

For the UART-to-SPI burst test, the last two lanes instead compute a source CRC and a pin-readback CRC. The host supplies length at assembly time. The longest image across all compiled lengths used 75, 69, 58 and 61 words by lane. A length of 256 bytes therefore does not imply a 256-byte instruction literal array.

Thirty-five simulated bursts covered eight sizes. Four reached 256 bytes, including a case with a maximum bit-width change of six clocks about a nominal 120. The training method assumes a usable preamble. It does not establish arbitrary within-frame drift tolerance.

# 7   Verification method and denominators
@ reports/competition/reference-timers.log reports/competition/fabric.log reports/competition/spi.log reports/competition/formal.log reports/formal.txt

## 7.1   Multiple observation boundaries

The pin driver loads real host frames into the RTL model and samples the pad outputs at each rising edge. The software instruction model instead compares the engine state against a separately implemented interpreter. A third test compares the token fabric to four software queues. Combining these counts into a single number of tests would obscure what each comparison can detect.

|119 154 231
|Campaign|Measured scale|Comparison boundary|
|Instruction model|10,049 programs and 3,223,000 cycles|33 operations, 10,000 seeded and 49 directed programs. One lane, fixed input, ready queues.|
|Queue model|100,005 cycles and 16 routes|Grants, valid heads and occupancy. Full queues stalled 72,306 times.|
|SPI transactions|100,000 selections and 800,000 bits each way|Five clock half-periods in 30,547,008 cycles. A separate timeout checks release.|
|Policy and codec|Depth 6 base, induction and cover runs|Selected transition masks, CRC updates and codec startup or kill.|

Queue accounting supplies an additional consistency check. The test accepted 133,758 tokens and received 133,352. Exactly 406 were discarded at reset. The difference is therefore explained without assuming that the queue drains across a reset. Comparing an uninitialized head on an empty queue would produce a meaningless disagreement.

## 7.2   Formal assumptions

The FIFO scoreboard tracks an arbitrary bit of accepted data through delivery. Selection of an arbitrary bit lets the same argument cover each position. The host property starts at synchronized inputs. It does not model the probability or resolution time of metastability at a package pin.

Induction establishes preservation of a specified relation under the transition assumptions. A cover witness separately shows that a target state is reachable. The two checks serve different purposes. In particular, a reachable fault does not by itself show that the implementation releases every relevant pad.

## 7.3   Dependence between checkers

Agents assisted with the RTL, models and checkers. They can share mistaken assumptions. We use negative controls, a record of failed grades and explicit observation boundaries to expose some of that dependence. Independent code paths are not evidence of independent human replication.

# 8   Mutations and tests of the tests
@ reports/competition/priority3/summary.log reports/competition/priority3/equivalence.csv reports/competition/priority3/module-equivalence.csv reports/competition/priority3/README.md reports/meta-check.txt

## 8.1   Accounting for surviving edits

A deterministic campaign changed selected assignments in temporary copies. Each row represents one variant. A simulation kill means at least one checked output or state disagreed with its expected value. A surviving variant remains in the raw data even after a formal comparison explains why the observed interface cannot distinguish it.

|110 84 94 114 102
|Module|Variants|Killed|Equivalent|Unresolved|
|Engine|2,002|1,959|43|0|
|Guard|94|93|1|0|
|Fabric|93|93|0|0|
|Codec|217|200|17|0|
|Host|467|380|87|0|
|Total|2,873|2,725|148|0|

The engine timer suite initially detected 1,673 of 2,002 variants. The remaining 329 exposed gaps in deadline age, sampling, program fetch and divider boundaries. Directed tests added 286 detections. They included high program addresses, paused deadlines and stalls with credit arriving on the final available cycle.

## 8.2   Conditions on equivalence

Each comparison reconstructs a mutant by digest and drives both instances with shared symbolic inputs. The reset case establishes a relation. An arbitrary transition must preserve that relation and output equality. Premises are checked for satisfiability.

The guard relation assumes static rules. Engine copies share the initial contents of unreset storage. The codec may differ in inactive phase data overwritten on launch. The host relation permits obsolete shift state while deselected. With these restrictions all 148 survivors have an explanation. The sample excludes unselected edits and cannot estimate the probability of an unknown failure.

## 8.3   Can a checker silently pass?

Eight probes replaced a checker with an accepting stub in isolation. The outer tests detected all eight. The probes covered challenge timing, burst readback, board CRCs, the contract audit, an SRAM address swap, a metal short, an equivalence certificate and a negative hold margin. A failure to execute the unmodified control is a separate error. Passing these probes only establishes sensitivity to the specific substitutions.

# 9   A failed grading oracle
@ reports/blind30/raw_summary.csv reports/blind30/comparison.jsonl reports/blind30/spec_audit/summary.csv reports/blind30/spec_audit/controls.jsonl reports/blind30/README.md

## 9.1   Sealed inputs and separate results

Thirty newly authored synthetic protocol briefs were supplied to an implementation agent. Replies consisted of firmware and configuration for the same frozen hardware. The first submission was hashed before the examiner's hidden vectors and reference programs were disclosed. The original evaluator graded captured edges against windows built from its reference implementation.

|177 104 223
|Procedure|Result|What was available|
|Sealed first run|15/30 tasks, 89/123 cases|Original windows and hidden stimuli. First-attempt replies were fixed.|
|Public-contract audit|30/30 tasks, 123/123 cases|Same replies, disclosed stimuli and explicit interpretations of the public timing rules.|
|Broken-program controls|39/39 rejected|Targeted changes to the programs used by the second evaluation.|

## 9.2   Why the grades diverged

The Manchester preamble task b08 illustrates a timing error in the reference. Its 40-clock delay was followed by a taken branch that added three more clocks. At a phase-sensitive point the expected reference edge had drifted by 27 clocks. The reference rejected a valid example and accepted a wrong command. The sealed program instead used a 39-clock delay with a one-clock fall-through comparison on the matching path.

The strobed-nibble task b13 also required a bit-order correction in the initial manual interpretation. Reading the actual stimulus before reversing it yields A and 3. A separate issue in b19 was the absence of a uniquely specified absolute start time. The audit documents its centering convention and the lower clamp of 40 clocks.

## 9.3   Interpretation

The original task score was 50 percent. The original vector score was 89 of 123, or 72.4 percent. Task aggregation treats one missed case as a failure regardless of the number of valid cases in that task.

The revised procedure checks payloads, timing and negative responses directly. It also checks release, absence of unexpected dedicated outputs and the terminal status. These checks reduce reliance on a particular reference schedule. They do not restore the blindness of the initial evaluation.

The archive keeps both outcomes. The later result supports expressiveness on these synthetic briefs under the recorded interpretation. It is neither a second sealed attempt nor a comparison to a commercial device. A stronger follow-up would publish a tolerance model before sealing and use separately administered stimuli.

# 10   Physical implementation
@ reports/final-checks.json reports/final-metal.txt reports/final-boundary.txt reports/final-precheck.xml reports/final-layout.png

!layout Figure 3. Filled layout of the four-engine design. The reported electrical and geometric results refer to the same GDS, identified by the digest below. The FPGA peers are absent from this layout.

## 10.1   A common physical checkpoint

The implementation occupies an 8 × 4 Tiny Tapeout allocation in IHP SG13CMOS5L. The physical archive binds the layout, netlists, extracted parasitics and delay data. Freezing those files before adding firmware avoids crediting later workloads with an unmeasured placement or a different route.

$ GDS SHA-256
70f155b9db61f9bfaaff4f85eb8ef000f6ba2a178b6bdfa9de901a5ba5338ce2

|145 359
|Check|Result at the filled checkpoint|
|Detailed route|Zero final DRC markers and zero antenna violations.|
|Shuttle precheck|10 checks passed.|
|Metal connectivity|45,078 DEF nets, 45,078 GDS clusters and 322,307 probe points. Zero unresolved points, split nets or shared clusters.|
|Boundary comparison|Matched with SRAM interiors excluded. Swapping two address wires in the negative control was detected.|

## 10.2   Why the boundaries matter

The connectivity audit asks whether named nets reach the expected metal components. Device comparison asks a different question about extracted elements and their terminals. Supply integrity depends on still other information, including current demand and grid resistance. A clean connectivity count cannot substitute for either of the latter checks. Section 11 records the outstanding physical failures explicitly.

# 11   Extracted timing and open checks
@ reports/extracted.csv reports/board/sta_derate_check/README.md reports/competition/timed.log reports/sram-controls.json reports/power-warnings.log reports/final-lvs.json

## 11.1   Three corners and one clock target

The baseline uses a 16.666 ns period, 0.250 ns clock uncertainty and early and late timing derates of 0.95 and 1.05. The derates were already present in the resolved constraints. Applying them twice would change the experiment. A read-only analysis reproduced baseline slack to six decimal places.

|175 100 108 121
|Corner|Setup ns|Hold ns|Hold at 0.100 ns|
|Slow, 1.08 V, 125 °C|+1.206608|+0.420016|+0.570016|
|Typical, 1.20 V, 25 °C|+5.986198|+0.172049|+0.322049|
|Fast, 1.32 V, -40 °C|+8.527636|+0.016895|+0.166895|

The earlier first route had slow-corner setup slack of -7.405454 ns with 2,732 setup violations. The final value is 8.612062 ns higher. Multiple implementation changes separate these checkpoints. The difference cannot be credited to one routing or synthesis parameter.

At all three corners the baseline violation counts for setup, hold, maximum slew, capacitance and fanout were zero. The last column changes only hold uncertainty. Its 0.150 ns increase in margin is an accounting effect. The fast baseline margin remains 16.895 ps. The audit reported zero maximum-slew warnings. A trailing unsupported command in a separate fast-corner experiment failed after the reported values were printed.

An instrumented SPI mode 0 replay checked 257 frames per extracted corner and all 256 previous-byte replies. It tests propagation through one scenario. Static timing supplies the setup and hold results. No corresponding gate-level campaign is claimed for the three newer protocol images.

## 11.2   Unresolved physical failures

The positive supply grid check failed. The analysis identified 49 reported obstruction regions around SRAMs and found zero intersections with source Metal4 drawing geometry. VGND passed. The obstruction comparison does not establish a continuous, adequately sized VPWR network. IR drop remains unverified.

Strict device LVS also failed. Isolated SRAM controls reproduce a resistor-class mismatch in RSC_IHPSG13_CDLYX1_DUMMY. The strict run skipped higher-level comparisons after the macro failure. Issue 239 in the IHP open PDK concerns a related case in another process variant [8]. It does not establish equivalence or provide a waiver for this layout.

> The timing result is positive. Full physical approval remains open pending the supply and device-level checks.

# 12   FPGA implementation and provenance
@ reports/board_60mhz/README.md reports/board_60mhz/evidence.sha256 reports/board_60mhz/bitstreams.sha256 reports/board_links/README.md reports/board/README.md reports/competition/arty-bus.json

## 12.1   Clocks and test fixtures

The board was an Arty A7-35T on pi3 with an XC7A35T-CSG324-1 and recorded IDCODE 0x362d093. The 100 MHz oscillator feeds a PLL. A 1 GHz VCO divided by 40 supplies the original 25 MHz design. The later builds use a 900 MHz VCO divided by 25 or 15, giving 36 or 60 MHz. The core uses FPGA RAM adapters in place of ASIC macros.

The lower-rate builds used openXC7. The 60 MHz builds used Vivado 2026.1 Enterprise under a 60-day evaluation license. Both columns below give tool projections in MHz. Only the 60 MHz builds supply the setup and hold slack in the final columns. The implementations include different observation logic and clock constraints. Their difference cannot be attributed solely to a tool choice.

|96 99 94 102 113
|Wrapper|openXC7|Vivado|Setup ns|Hold ns|
|Bus|47.83|60.08|+0.021|+0.036|
|Link|50.05|60.50|+0.138|+0.015|
|CAN|48.89|60.63|+0.174|+0.061|
|Veto|44.42|61.37|+0.372|+0.024|
|ARP|41.99|61.81|+0.487|+0.021|
|USB|41.77|62.21|+0.591|+0.024|

For a target period T and setup slack S, the approximation 1 / (T - S) gives a projected clock limit when the critical constraint scales with that clock. This conversion does not re-run placement or timing at the higher rate. The achieved board experiment uses the fixed PLL ratio.

## 12.2   Reading the reports

All six builds met internal clock timing. The 60 MHz reports flag missing input and output delays. The earlier open-source router reports an incomplete clock-delay model. Neither observation provides an off-board timing guarantee. The generic bus wrapper was timing-only because the JD connector lacked an attached peer.

The new archives include timing reports, scripts, captures and programming logs. The 36 MHz summaries give full image hashes. Despite its filename, bitstreams.sha256 in the 60 MHz archive lists six names without digests. The README gives short prefixes only. Verification of that archive proves consistency of the retained files. It cannot prove the identity of an absent binary or bind it to a particular programming event.

# 13   UART rate boundary
@ reports/board/pi3-cliff-fine.jsonl reports/board/pi3-extended.jsonl reports/board_60mhz/pi3-link-60mhz.jsonl verification/board_audit.py

!uart Figure 4. The upper axis includes the full set of requested rates. The lower axis enlarges the final accepted and first rejected requests. The threshold is computed from the minimum programmed half-period.

## 13.1   Transport and comparisons

The Pi sent commands over JA1–4 and UART data through the FT2232H. The 25 MHz image accepted 1,309 eight-byte bursts and rejected 27 requests. Logs retain full CRC evidence for 1,306 accepted and 26 rejected cases. Status summaries cover the remaining four. At 25 MHz the observed boundary was 520,000 to 525,000 baud, bracketing the nominal 520,833.33 baud limit.

The 60 MHz experiment recorded 30 outcomes. Thirteen sweep requests passed. Four produced 0x9BBD0050. Twelve clean or injected pattern trials passed at 1 Mbaud, followed by recovery at 115,200. Injection changes a sampled return bit. Correct detection requires the specific CRC predicted for the altered stream.

## 13.2   A discrepancy worth measuring

Two half-periods of 24 clocks imply 60 MHz / 48 = 1.25 Mbaud. The highest accepted request exceeds that value by 0.8%. The archived account suggests a 3 MHz divisor model. The high-speed driver path in [7] instead rounds 96 MHz divided by requested baud to an integer. Divisors 76 and 75 imply about 1.263 and 1.280 Mbaud respectively. Both exceed the nominal bound.

The exact driver configuration and bit widths at the receiver were not recorded. Receiver quantization and the actual divisor remain open variables. A logic-analyzer measurement of the training pulse and serial data would distinguish these explanations.

# 14   Fault during ongoing transfers
@ reports/board/pi3-concurrent-veto.jsonl reports/board_60mhz/pi3-veto-60mhz.jsonl reports/board_60mhz/wrappers/arty_veto_60.v reports/competition/containment-0.log reports/competition/containment-2500.log reports/competition/containment-5000.log reports/competition/containment-7500.log

!veto Figure 5. Time is relative to I2C activity in the board peer. The link flags establish overlap at IRQ. This figure does not infer an SPI start time from the event record.

## 14.1   Matched runs and board observations

A separate paired simulation campaign covered five fault causes, 2,000 pairs each. Across 120,871,301 compared cycles the trigger-to-IRQ counts were nine or twelve clocks. That experiment starts at an external trigger and includes firmware execution. It does not measure just the guard logic.

At 25 MHz the board received a clean transfer, a veto and a recovery at each of four UART rates. The 60 MHz trial extended the set to six rates. All 18 recorded cases matched their intended outcomes. The Pi drove the host SPI and UART. The I2C target, separate SPI controller and P7 monitor resided in the FPGA.

## 14.2   Interpreting the event word

Each 60 MHz veto returned status 0x20000054 and trace 0x2C180613. The trace identifies cause 2, engine 3 and PC 6. The peer observed no prohibited drive. It recorded SPI response A5 C3 25, address octet A4 and the expected byte on I2C. A zero in each ACK sample means the target pulled the line low.

The maximum SCL rise-to-rise interval was 303 clocks. The IRQ counter was 82 in all six fault cases. The common counter value supports repeatability within this setup. It cannot establish a bound from the first illegal instruction without observing the request itself.

# 15   CAN receive and acknowledgment
@ reports/board_60mhz/pi3-can-60mhz.jsonl reports/board_links/pi3-can-mode1.jsonl reports/board_links/pi3-can-mode1-sweep.jsonl reports/board_60mhz/wrappers/arty_can_60.v tools/can_rx.py

!can Figure 6. A segment of the captured standard data frame. The sender releases the bus in the ACK slot. The receiver pulls low. Both recorded return values observe the same conductor.

## 15.1   Loopback through the host connector

At 500 kbit/s the receiver has 120 clocks per cell at 60 MHz and 72 at 36 MHz. E2 supplies a precomputed frame. E0 removes stuffed bits and maintains sample deadlines. E1 validates the frame format and DLC and checks the CRC-15 remainder [3]. The ACK decision is made by the program on the core.

The fixture combines the sender and receiver at logic level before driving JA3. The signal traverses the Pmod HAT through BCM9, configured as an input, and re-enters at JB3 [6]. The capture exposes the sender, ACK mask, returned bits and de-stuffed stream. Bitwise agreement is tested against sender AND inverse ACK mask. The 60 MHz monitor samples once per bit and measures the asserted duration with a separate counter.

## 15.2   Result and exclusions

At 60 MHz all 16 positive cases produced a 120-clock ACK. All 23 negative cases were silent, including each individual CRC-15 bit flip. At 36 MHz the counts were 16 ACKs of 72 clocks and 26 silent cases. Each width corresponds to two microseconds. The observed return in the example changes only at the expected ACK cell.

The two engines and the sender use a common oscillator. No SN65HVD230, differential CAN_H/CAN_L pair, independent oscillator or vehicle network was present. Arbitration, phase resynchronization, error confinement and general controller compliance remain outside the experiment.

# 16   Low-speed USB interrupt IN
@ reports/board_60mhz/pi3-usb-60mhz.jsonl reports/board_links/pi3-usb-ls.jsonl reports/board_60mhz/wrappers/arty_usb_peer_60.v tools/usb_in.py

!usb Figure 7. Three actual device responses decoded from packed peer cells. K and J are differential logic states. SE0 denotes both lines low. The captures retain cell states rather than analog edge shapes.

## 16.1   A deliberately small endpoint

The program starts configured with a device address, endpoint number and two reports. The compiler constructs a wire comparator for the complete IN token, including its CRC5 and stuffed bits. Two lanes generate output states simultaneously. A dispatcher and a handshake observer control progression between reports. This division fits within four instruction memories.

A missing or corrupted ACK should leave the same report available. A valid ACK advances the sequence from DATA0 to DATA1. After both reports are acknowledged, later polls return NAK. These tests exercise the data toggle and retry behavior of a narrow transaction subset [4].

## 16.2   Decode from the captured cells

For each clock configuration the four images produced 44 silent cases and 28 replies. The observer recovered synchronization, decoded NRZI, checked stuffing, verified the PID complement and checked a CRC-16 residue of 0x800D on data packets. The 60 MHz replies began after 141 to 143 clocks. At 36 MHz the range was 85 to 87. There were no recorded glitches or cell alignment errors.

The FPGA host peer supplies cell sequences over an internal digital path. Its transaction log verifies responses to the supplied traffic. It cannot establish behavior during reset, address assignment, descriptor requests, enumeration or host operating-system interaction. A physical USB transceiver and connector were absent.

# 17   Ethernet address resolution
@ reports/board_60mhz/pi3-arp-60mhz-10mbps.jsonl reports/board_links/pi3-arp-36mhz.jsonl reports/board_60mhz/wrappers/arty_arp_peer_60.v tools/arp10.py

!arp Figure 8. The first request and reply in the 60 MHz record. The target fields in the reply depend on the incoming sender. The four transmitted FCS octets are shown in wire order.

## 17.1   A response generated from the request

For a minimum-size broadcast IPv4 ARP request [5], the program retains the sender hardware address and queues the sender IPv4 address. The receive codec checks the CRC residue. Two lanes filter the preamble and protocol fields and subsequently serialize the reply. An XOR in the fixture combines NRZ data and phase. The transmit path generates a fresh FCS.

Each run supplied two local identities and produced six valid replies. All 17 unmatched, malformed or length-altered inputs were suppressed. The decoder recomputed the FCS over the 60 octets after the preamble and before the check sequence. A response lasted 576 bits or 3,456 clocks. The hardware peer measured a 641-clock gap. The RTL bench reports 640 clocks using its own index convention.

## 17.2   Rate provenance

A six-clock bit cell corresponds to 10 Mb/s at 60 MHz and 6 Mb/s at 36 MHz. The two JSONL files are byte-identical. Counts expressed in clocks cannot demonstrate which oscillator rate was in use. The rate attribution depends on the clock wrappers, programming records and timing reports. The logs do not constitute independent physical rate measurements.

The peer provides an aligned, framed Manchester signal. The receiver samples the second half of each bit. This does not test clock recovery, every Manchester transition, an Ethernet PHY, magnetics, RJ45 transmission or a general IP stack.

# 18   Limitations and future work
@ BUGS.md reports/board_60mhz/evidence.sha256 reports/board_links/evidence.sha256 reports/competition/README.md AI_USE.md

## 18.1   What counts as a hardware result

At 36 MHz there were 137 expected outcomes across three workloads. At 60 MHz there were 182 across five. These totals count individual requests, negative controls and recovery cases. They are not independent samples from a population of devices. A small number of images and one FPGA board supply the evidence.

|139 54 141 170
|60 MHz workload|Cases|Expected output|Negative or fault behavior|
|UART to SPI|30|26 accepted|4 deliberate rejections|
|Concurrent veto|18|6 clean, 6 recovery|6 vetoes during transfers|
|CAN base data|39|16 ACKs|23 silent cases|
|USB interrupt IN|72|28 responses|44 silent cases|
|Ethernet ARP|23|6 replies|17 drops|

## 18.2   Experiments that could change the conclusion

A two-node CAN bench should use separate clocks and transceivers, with a third observer recording both bus levels and TXD. The decision point is whether the ACK still lands in its slot under rate mismatch. The present loop shares the clock and cannot answer that question.

USB testing needs a control endpoint and descriptor sequence before an external host can enumerate a device. Ethernet testing needs an interface to a physical transceiver and a peer that can vary arrival phase independently. In both cases, testing malformed signaling separately from address matching would distinguish physical reception failures from intentional silence.

For the ASIC, the next evidence should include supply continuity, current assumptions, a grid analysis and a successful device-level comparison. FPGA activity cannot resolve these items. A positive timing margin at a nominal extraction also leaves uncertainty about effects outside the analyzed corners.

Finally, an independently administered challenge should separate test authorship from implementation and preserve both specifications and executable tolerances before the first submission. This would address the largest procedural limitation of Section 9.

## 18.3   Conclusion

Within static ownership rules, Omega can deny a prohibited drive while independent digital activity continues. The strongest direct evidence is the combination of cycle-matched traces and captures that retain both the output decision and the concurrent payload. The experiments establish specific protocol operations with explicit peer boundaries. The remaining risks concern dependencies across lanes, external electrical behavior and incomplete physical verification.

# 19   Reproducibility and references
@ docs/competition.md verification/bench/run.sh docs/figures/pi3.py reports/design.sha256 reports/competition/evidence.sha256

## 19.1   Reproduction order

The core and archived sign-off summary are pinned to 554737d. The two board archives were integrated at 0696f2c. Figure generation was committed at f58524c. Run these checks in the repository root. The archive paths for the three board manifests are relative to the directory holding each manifest.

$ shasum -a 256 -c paper/sources.sha256
for d in board board_links board_60mhz; do
  (cd reports/$d && shasum -a 256 -c evidence.sha256) || exit 1
done
python3 docs/figures/pi3.py --check
python3 verification/priority3/results.py
make competition

The full digital suite requires Python 3.11, Verilator 5.054 or later, a C++20 compiler, Icarus Verilog and Make. See docs/competition.md for replay prerequisites. The report can be rebuilt independently from the retained files. Each page gives short identifiers for key local sources. The full SHA-256 list in paper/sources.sha256 includes the drawing inputs and generator.

## 19.2   Development disclosure

The author directed the design and co-authored the implementation with agents. Agents assisted with RTL, models, trials, analysis and writing. The examiner and implementation roles were separated for the sealed exercise. The results have not undergone independent human replication or external peer review.

## References

[1] Raspberry Pi, Hardware APIs, Programmable I/O, Pico SDK documentation. https://www.raspberrypi.com/documentation/pico-sdk/hardware.html

[2] YosysHQ, Mutation Cover with Yosys, overview and equivalence checking. https://yosyshq.readthedocs.io/projects/mcy/en/latest/

[3] Robert Bosch GmbH, CAN Specification, version 2.0, part A, 1991. https://esd.cs.ucr.edu/webres/can20.pdf

[4] USB Implementers Forum, Universal Serial Bus Specification, revision 2.0, chapters 7 and 8. https://www.usb.org/document-library/usb-20-specification

[5] D. Plummer, An Ethernet Address Resolution Protocol, RFC 826, 1982. https://www.rfc-editor.org/rfc/rfc826.html

[6] FPGAs Online, Arty A7 wiring to a Raspberry Pi, Pmod HAT mapping. https://docs.fpgas.online/en/latest/boards/arty-a7/setup/wiring.html

[7] Linux kernel, drivers/usb/serial/ftdi_sio.c, high-speed rate selection. https://github.com/torvalds/linux/blob/master/drivers/usb/serial/ftdi_sio.c

[8] IHP Open PDK, SRAM macros failing LVS, issue 239. https://github.com/IHP-GmbH/IHP-Open-PDK/issues/239
