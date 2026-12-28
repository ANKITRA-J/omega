# Three single-engine firmware experiments

These experiments use the pin-level [Verilator harness](../../verification/bench/chip.cpp) with the frozen design at `554737d`, a functional SRAM model and nominal 60 MHz cycles. An agent helped develop the programs and independent peer checks. The [recorded results](peers.txt) cover 269 simulated sessions. None contributes to the physical Arty totals.

Run from the repository root with Python 3.11+ and Verilator 5.054+. The recorded run used 5.055 devel with timing disabled. The host loads programs over the ordinary 48-bit port. Each test checks the final status, interrupts, allowed pad enables and release.

```sh
sh verification/bench/build.sh
python3 verification/bench/extra_links_check.py > build/competition/peers-extra.txt
diff -u reports/extensions/peers.txt build/competition/peers-extra.txt
python3 tools/extra_links.py hdlc --octets 12 > build/competition/hdlc.hex
python3 tools/extra_links.py rt > build/competition/rt.hex
python3 tools/extra_links.py swd > build/competition/swd.hex
```

The [generator](../../tools/extra_links.py) emits one hexadecimal host transaction per line, ending in SEAL and RUN. The [peers](../../verification/bench/extra_links_check.py) construct stimuli and decode responses separately from that generator. One session processes one frame, command or read. Every row fits one 256-word instruction bank.

| Engine | Words | Pin contract | Observations |
|---|---:|---|---|
| E0 | 127 | P4 NRZ input, P2 CRC scratch, P5 result | 84 accepted frames, 19 silent errors, 1 explicit abort |
| E1 | 241 | P6 Manchester command, P7 status and data | 8 two-word replies, 85 silent controls |
| E2 | 126 | P0 SWDIO, P1 SWCLK, P3 scratch and result | 32 exact reads, 32 parity failures, 8 other error outcomes |

## HDLC bit-synchronous integrity check

The receiver checks [HDLC-like framing](https://www.rfc-editor.org/rfc/rfc1662.html#section-5) at one bit per 60 cycles, starting at the first falling edge from idle high. Select 2–29 octets before the FCS when generating the program. Both 0x7e flags are mandatory. Each zero after five consecutive ones is consumed without advancing the CRC. Seven ones inside the body produce a 48-cycle abort marker. A valid frame produces a 16-cycle pulse. The firmware checks the MSB-first CRC-16 residue 0x1d0f. The peer uses a reflected 0x8408 recurrence, checks the 0x906e test vector and flips each FCS bit individually. The receiver reports integrity only. It has no frame store, shared flags, clock recovery or SDLC link state.

## MIL-STD-1553B transmit response subset

A unicast RT at address 3 accepts a transmit command for subaddress 2 or 3 with word count one. It checks 40 half-bit samples including sync and odd parity. The response is a status word 0x1800 followed by 0xa55a or 0x1973. The peer checks every cycle of the two 20-bit words, opposite sync polarities, 30-clock half cells and odd parity. Both branches start 360 clocks after the command ends, or 480 clocks (8 µs) from the parity midpoint to the status sync midpoint. Controls flip each half cell in each command and exercise other addresses, directions and counts. This is a sampled binary interface with fixed response data. Analog coupling, a redundant bus, broadcasts, mode codes and general message handling are outside this experiment.

## SWD read-only transaction

The host issues DP IDCODE reads to a synthetic target already in SWD mode. The target changes data on falling edges. The test checks the 0xa5 request, direction across clock edges, single-cycle turnarounds, OK, WAIT with one bounded retry and FAULT with overrun detection disabled. Firmware computes even parity over 32 LSB-first bits and the parity bit. After SWCLK releases, the P3 high duration encodes success (16 clocks), corrupt parity (24), repeated WAIT (32), FAULT (40) or unexpected ACK (48). Success alone exposes four bytes on P3 with four clocks per bit and one LOAD cycle per byte. The peer compares this complete record, including the eight low clocks before the first LOAD. The synthetic invalid-ACK peer releases the line. Line reset, recovery from a target that continues driving, writes and real debug adapters are outside scope.

## Matched three-protocol control

The [four-engine test](../../verification/bench/extra_concurrent.py) runs the three programs together. During the 1553 status or data word E3 requests a high level on P7 while its owner E1 drives low. At both injection times a transition of SWCLK occurs within 140 cycles before and after the IRQ, and the HDLC input is inside its frame. The control substitutes a single NOP. Peers check an intact 1553 reply, valid HDLC event and exact 32-bit SWD result in both executions.

Two subaddresses, two retry paths and two injection offsets give [eight matched pairs](concurrent.txt). The first IRQ appears at index 1778 or 2908 from the first post-load sample. These are workload offsets. For each pair the bench compares all 8,680 samples directly, then logs the SHA-256 of the two bytes per sample in drive, enable order. The dedicated interrupt differs as intended. Status and the last trace entry must identify cause 1, E3 and PC 1. The test then aborts and checks reset state. This is a finite comparison alongside the [symbolic bounds](../../formal/bounds/).

```sh
python3 verification/bench/extra_concurrent.py > build/competition/paired-extra.txt
diff -u reports/extensions/concurrent.txt build/competition/paired-extra.txt
shasum -a 256 -c reports/extensions/evidence.sha256
```
