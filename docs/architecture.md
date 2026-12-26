# Programming Interval Omega

## Clock and pin model

All state advances on the rising system clock. Inputs go through two synchronizer registers. The host and the program both see synchronized levels. Reset is synchronous, active low. Deselecting the project also clears it. Host abort on UI3 is synchronized. Abort cancels the session and releases bidirectional pads. Dedicated outputs return to logic zero.

| Port | Purpose |
|---|---|
| UI0, UI1, UI2, UI3 | Host CS active low, SCLK, MOSI, abort active high |
| UO0, UO1 | MISO and active-high error or trace freeze |
| P0 to P7 | Corresponding UIO pads, separate data and output-enable registers |
| Input selectors 8 to 11 | UI4 to UI7 |
| Input selectors 12 to 15 | Internal drive bits on P0 to P3, irrespective of enable |
| Output selectors 8 to 13 | UO2 to UO7, push-pull only, no physical high impedance |

## Host

Use SPI mode 0, MSB first. One CS assertion carries exactly 48 bits. Use a minimum of three core clocks per half-period with data stable before each rising edge. Leave eight or more clocks with CS high to allow a trace read to retire. The packet fields are command [47:44], lane [43:42], index [41:32], data [31:0]. MISO sends 0x4F4D followed by the previously latched reply. Send a NOP to clock out a read result.

| Command | Effect |
|---|---|
| 0 NOP | Clocks out the previous reply |
| 1 CODE | Append data [15:0] at the specified index, starting at 0 and increasing by one per engine |
| 2 CFG | Write a configuration word before sealing |
| 3 SEAL | Compare data with CRC-32/MPEG-2 over all complete CODE and CFG frames in transfer order. Seed FFFFFFFF, polynomial 04C11DB7, no reflection or final XOR |
| 4 RUN | Start nonempty engines selected by data [3:0] together, once per sealed image |
| 5 ABORT | Reset the loader, CRC, execution state, permissions, queues and trace pointers |
| 6 READ | Read the indexed status of the selected engine |
| 7 TRACE | Read one SRAM word while frozen or stopped. An unavailable read returns FFFFFFFF |
| 8 DEBUG | Pause mask [3:0] and one-cycle issue permission [7:4]. A cycle need not retire an instruction. Timers and safety checks continue |

The CRC checks transmission integrity. It does not read SRAM back or authenticate the host. A short or long frame, illegal configuration, incorrect CRC or write after sealing latches a loader error. Abort begins a new session. An already running engine continues after a rejected host write.

### Configuration and readback

| CFG index | Encoding |
|---|---|
| 0 to 13 | Pin rule. Bits 1:0 owner, 3:2 mode 0 disabled, 1 open-drain, 2 push-pull. Bits 15:4 maximum consecutive driven-low clocks, 19:16 minimum active duration, 23:20 turnaround after release. A zero timing field disables its check |
| 16 to 31 | Policy row. Bit 31 enables. Bit 28 requests freeze on match. Bits 27:24 abort mask, 23:20 next state on miss, 19:16 next on match, 15:8 expected byte, 7:0 comparison mask |
| 32 | Per engine upper [31:16] and lower [15:0] period bounds. Both positive, lower no larger than upper |
| 33 | Per engine signed bias [23:16] and maximum period change [15:0]. Zero allows any change within the bounds |
| 40 to 43 | Lane selects codec 0 or 1. Write assignment, polynomial, seed and phase durations respectively. Assignment has engine [1:0], enable [2], stuffing limit [5:3]. Shape bytes low to high give first and second phase of zero, then first and second phase of one |

| READ index | Result from most to least significant |
|---|---|
| 0 | Four fault nibbles with E0 lowest in bits 19:16, 4 reserved bits, pause mask, wrapped, frozen, load error, sealed, run mask |
| 1 | PC, 5 flags, 3-bit token kind, TX, RX |
| 2, 3 | Period and last interval, or maximum and minimum measured intervals seen by ADAPT |
| 4 | Policy state, four 3-bit queue fills with E0 lowest, minimum raw interval distance to bounds |
| 5 | 14 zero bits, 9-bit program length, 9-bit next trace write pointer |
| 6, 7, 8 | Loader CRC, assigned codec CRC, or 4 zero bits followed by 14 internal enables and 14 data bits |

### Execution

Each lane owns a 256×16 single-port instruction SRAM. The fetch path holds the next word across a stall. Sequential instructions normally issue every clock. Taken branches add two refill clocks. Reaching the end of an image without HALT faults. Programs cannot write code, configuration or another lane's registers.

The canonical opcode numbers are in [interval.yaml](../spec/interval.yaml). The header is generated and checked. Operand decoding and the execution logic are handwritten. Numeric arguments accept decimal and hexadecimal. Labels are local to a program. `word` can encode an arbitrary 16-bit instruction for negative tests.

| Assembly | Semantics |
|---|---|
| `pin 0 low @6` | Request low on P0 and spend six clocks including issue. Actions are low, high, z and od1. Both z and od1 release a UIO pad. The optional duration is 1 to 64 |
| `imm 0xa6`, `out 0 lsb pp`, `in 2 msb` | Load TX, send and shift one bit, or shift a sample into RX. LSB mode shifts right, MSB shifts left. Output mode od releases for a one. IN and OUT accept durations |
| `count 8`, `loop label`, `jmp label`, `if 4 1 label` | 8-bit counted loop, unconditional branch or branch on pin equality. IF targets are below 128 |
| `call label`, `ret` | Four return addresses. Overflow, underflow and call at address 255 fault |
| `store 0`, `load 0`, `save 0`, `readreg 0` | Write TX to R0, restore TX, write RX to R0, restore RX. Eight 8-bit registers |
| `wait 4 1 16`, `seek 4 0 16` | Block until the level matches or 2^exponent samples fail. Exponent is 1 to 16. WAIT captures the saturated elapsed count and restarts it. SEEK preserves the measurement |
| `mark`, `scale 2` | Restart elapsed counting, or divide the interval and wait sampling clock by 2^s, s from 0 to 12. Pin match is evaluated every cycle |
| `adapt 1`, `period`, `reject` | Two-cycle update from (dt shifted right by s) plus signed bias, clipped to the envelope, then slew limited. s ranges from 0 to 6. PERIOD copies P into dt. REJECT faults on any flag in bits 4 to 1 |
| `after 30`, `late label` | Set a threshold, then branch if the measured interval meets or exceeds it |
| `anchor`, `tick 521`, `tick p`, `delay 40` | Start an absolute sequence, wait for the next deadline in core clocks and restart the sequence, or consume a fixed duration. A late TICK faults. TICK supports 1 to 4095 or the 16-bit period register. DELAY supports 1 to 4096 |
| `put 1 data rx`, `get` | Enqueue a 32-bit token to E1, or read the local queue into kind, flags, dt, RX and TX. Either operation faults after 65536 blocked clocks |
| `codec crc 0`, `unpack`, `pack` | Execute one codec command on a selected pin, append a decoded bit to RX and copy the stuffing marker into flag 1, or copy the high and low CRC bytes to TX and RX |
| `swap`, `invert`, `clear`, `nop`, `halt` | Exchange TX and RX, complement TX, clear RX and flags, do nothing or stop the lane |

Codec operations are crc, nrzi, manchester, pwm, unstuff, stuff, sample and reset. CRC is a left-shifting bit step. SAMPLE decodes NRZI. The two-phase modes schedule both transitions and block the issuing engine for the symbol. Account for issue and spacer cycles in the overall cell period. STUFF consumes a TX bit even on insertion. The caller must reserve the insertion slot. Do not use it as a transparent packet encoder.

### Token queues and trace

A token holds kind [31:29], flags [28:24], elapsed ticks [23:8] and payload [7:0]. Kinds in order are data, interval, start, end, anomaly, fault, cmd and sync. Flag 0 carries the matched level, flag 1 marks elapsed saturation or a codec insertion and flag 4 marks clipping or slew limiting. Other flag bits are carried through. Each destination accepts one writer per cycle by rotating priority into its own four-word FIFO. A full queue cannot accept until the cycle after a pop. A continuously eligible sender wins within four available grants.

Pin ownership is exclusive. The masked policy sees the registered driven value or synchronized external input on each bidirectional pad. A local veto releases the owner's UIO pins on the offending edge. A halt or internal engine exception releases on the following guard edge. Safety release takes priority over a minimum duration. There is no analog contention sensing.

Read the latest trace entry at (write pointer minus one) modulo 512. Only entries written in this session are meaningful. Each word stores cause [31:28], engine [27:26], PC [25:18], elapsed clocks minus one [17:8], and observed P7 to P0 [7:0]. A heartbeat prevents longer gaps. Only one entry fits per clock. Veto, stop and send have priority in that order, with lower engine index first. Concurrent secondary events can be lost. A pure level-change entry has no reliable engine attribution. Read the status nibbles as well.

Fault codes 1 to 6 represent ownership or mode, active high on open drain, excessive low time, short active pulse, insufficient turnaround and policy abort. Codes 7 to 13 represent program bounds, invalid instruction or stack, wait timeout, missed deadline, queue timeout, codec error and rejected flags. Trace codes 14 and 15 indicate a token send and policy freeze.

### Burst readback example

E0 uses the first low pulse of a 0x55 training byte to estimate a UART bit period. It seeks the remaining training edges and locks to the start of each subsequent octet. It samples the start bit near its center, samples eight data bits LSB first and checks the stop level. An invalid start or stop raises P6 for 64 clocks and halts E0. Other lanes can time out waiting for data.

E0 sends the byte and its measured period to E1 and E2 in separate queue operations. E1 schedules one SPI half-cycle per half of that period, rounded down to a whole clock. E2 checks the received bytes in MSB-first order. E3 ignores the queues and samples P0 on synchronized P1 rising edges while P3 selects the transfer. P3 needs an idle pull-up. After eight transfers the host reads the two codec CRCs. A mismatch is a host observation and does not trigger the chip's fault interrupt.

The sweep checks alternating one-clock lengthening and shortening of payload bits. It does not establish arbitrary jitter tolerance, a continuous stream of unlimited length or immunity to analog bus faults. The SPI readback path must reflect actual pin levels for this monitor to observe a wire error.
