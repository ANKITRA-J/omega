# Interval Omega competition plan

This is a shared work plan for the owner and collaborating agents. Read [HANDOFF.md](HANDOFF.md) before making changes. Goals below are targets. Only measured results with evidence belong in the scorecard. Work in priority order without calendar deadlines.

**The experiment** — Can the same four-engine chip handle unfamiliar transactions, translate traffic and contain a faulty program while the other engines maintain their wire timing? Show a judge how to program it and how to falsify each claim.

## 1. Preserve the silicon baseline

- Compare the working tree against commit `554737d` for src, configuration and ISA. Freeze the filled GDS, physical archive and antenna repairs. Check the full GDS hash against the archived report. Do not regenerate the physical build for firmware changes.
- Preserve the 16.666 ns constraint, three extracted corners, electrical checks, detailed-route DRC, antenna and precheck evidence. Keep strict LVS and VPWR failures visible. IR drop is unverified. For any separate future hardware revision repeat full physical and functional verification.
- Keep new logs apart from the existing sign-off evidence. Record inputs, versions, reproducible commands, seeds, failures and scope. Run the baseline regression on an isolated checkout.

## 2. Prove programmability on frozen hardware

- Prioritize JTAG TAP/IDCODE, SWD request/turnaround/ACK/read, PS/2, SPI target, I²C target with read, repeated START and stretch, 1-Wire ROM, I²S and LIN response.
- Extend to DMX512, DALI, Microwire, NEC, RC-6, Wiegand, SENT, TDM, CAN 2.0A, WS2812, quadrature and DShot. Keep existing UART, SPI and I²C controller cases. Aim for 25 useful families or applications. Roles, speeds and modes of one protocol do not inflate the family count.
- Explore S/PDIF TX, low-speed USB and 10BASE-T after measuring the cycle budget. Distinguish replay, encoding, packet transactions, real peers and electrical compliance. Require a suitable interface for real buses.
- For every workload publish the firmware, loader configuration, independent decoder or peer, input variation, timing checks, negative controls, words per lane, trace and limits. Mark TX/RX, peer type and measured rates. Include failures.

## 3. Make the four-engine advantage measurable

- Compare identical traffic with a benign fourth program and a faulty one. Compare SPI data, enables and edge times every cycle, independent CRC, fault PC/cause and trace freeze. Exercise ownership, open drain, maximum low, runt pulses, turnaround, timeouts and bad framing. Target 10,000 seeded containment trials.
- Vary trained rates and jitter. Extend 8-byte bursts to 256 bytes within the four-entry queue and 256-word program limits. Test clean, corrupted and recovered transfers. Show which steps require the host. Distinguish CRC readback faults from the separate lane-veto workload.
- Demonstrate additional bridges (UART to I²C, PS/2 to SPI, SPI to UART), concurrent workloads and host-assisted capture, infer, assemble and replay with held-out payloads. Verify outputs externally and publish error bounds.

## 4. Keep a genuine blind challenge

- [Blind-30 results](reports/blind30/README.md) on frozen `554737d` include 30 synthetic exchanges authored by a separate agent. The sealed run scored 15/30 (89/123 cases), below the original 27/30 target. A public-spec checker written after disclosure passed 30/30 (123/123) on identical firmware and rejected 39/39 negative controls. Preserve both results as simulation evidence.
- For any extension to 50, use fresh cases, agree on the launch event and tolerances, and verify an input-derived decoder against malformed programs before sealing. Include bidirectional exchanges, conditional responses, novel encodings, dynamic timing, concurrency and faults.
- Freeze eligibility, wire limits, scoring, spec and hidden vector hashes before implementing. Keep private vectors away from authors until firmware hashes are locked. Use an independent oracle. Publish all attempts and separate first attempt, reruns, failures and partial results. Aim for 27/30 initially. Known public protocols and self-generated vectors are practice only.

## 5. Expand verification with useful coverage

- Extend the instruction model towards codec, queues, backpressure, dynamic inputs, pause, policy and multiple lanes. Target 10,000 programs, one million model cycles and 100,000 randomized transactions. Report units separately.
- Extend formal checks for arbitration, safety, codec, timeout, recovery and isolation. Distinguish covers, bounded checks and induction. Mutate only temporary copies. Pilot deterministic mutants, scale toward 1,200 if useful and classify killed, survived, invalid, timeout and proven equivalent.
- Pilot additional representative SDF workloads on the same frozen netlist and delays. Scale toward 250 scenarios per corner only if practical. Never mix RTL, zero-delay gate simulation, SDF and static timing results.

## 6. Physical validation

- Verify the assigned Arty A7-35T and wiring against [arty.md](docs/arty.md). Check standalone LEDs before the external link. Save bitstream hashes, board identity, logs, host settings and captures. Verify any new wrapper separately.
- Exercise rate, recovery, bad data and concurrency. Scale 1,000 to 100,000 to one million wire transactions if feasible. Define transaction boundaries, payload count, errors and retries. Separate loopback, Pi traffic, external instruments and commercial peripherals. No board claim from bitstreams or simulation.

## 7. Programming tools

- Thin Python API over the existing assembler, resource reports, pin checks, static deadline analysis where provable, explicit unknown bounds, trace decoder and SVG waveforms. Include one-command reproduction and a worked example.

## 8. Compare evidence

- Compare PRISM, Tessera, Chronium, MarcosAsh, Four-Hart, Wirelingo and other relevant entries at identified revisions. Use comparable tasks, actual throughput, independent tests, programming effort, area, fault isolation and hardware evidence. Separate author reports from reproduced results. Avoid invented ranking scores.

## 9. Release

- Update README, BUGS, AI disclosure, source hashes and evidence links. Keep a single current Arty guide. Validate the exact GDS/precheck path and clean checkout. Prepare a short fault-during-transfer demo. Keep external publishing, push and submission pending owner authorization.
