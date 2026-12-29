# CAN, USB and Ethernet on Omega

These three firmware images run separately on the [frozen four-engine core](architecture.md) at `554737d`. The [digital tests](../verification/bench/links.py) load ordinary 48-bit host words, drive external pins, then decode the resulting pins and enables. The host makes no packet decisions during an exchange. The original results below are **E3, interactive RTL simulation**. The [36 MHz](../reports/board_links/) and [60 MHz](../reports/board_60mhz/) experiments add FPGA evidence with distinct peer configurations. The [earlier Pi trials](../reports/board/README.md) covered other workloads.

## Results

| Workload | Valid inputs and responses | Negative cases | Instruction words by engine at 60 MHz |
|---|---|---|---|
| CAN base data frames | 383 exact one-bit ACKs, including three single-frame runs | 221 cases with TXD released | 98, 128 in repeat mode |
| USB low-speed interrupt IN | 91 polls across 13 images. 39 DATA0, 26 DATA1, 26 NAK | 143 invalid or unmatched tokens drew no reply | Up to 209, 203, 122, 80 in these images |
| Ethernet ARP | 24 requests, each with a requester-specific 72-byte reply including preamble and FCS | 72 cases with no TX enable | 194, 148, 158, 211 |

[Verilator results and packet hex](../reports/competition/links.log) use behavioral IHP memories. CAN and USB counts are **per clock configuration**. The simulation ran the same cases at the 60 MHz ASIC target and the 36 MHz FPGA adapter target. Ethernet uses only 60 MHz. Each engine has 256 words. No propagation delays or external analog effects are modeled. The [Icarus board test](../reports/competition/bus.log) separately exercises the Arty wrapper with FPGA memory models.

## Live experiments on pi3

| Signal path | [36 MHz openXC7](../reports/board_links/) | [60 MHz Vivado](../reports/board_60mhz/) |
|---|---|---|
| CAN Mode 1 at 500 kbit/s | 42/42, 16 ACKs of 72 clocks, 26 silent | 39/39, 16 ACKs of 120 clocks, 23 silent |
| USB low-speed at 1.5 Mb/s | 72/72, 85–87 clocks to reply | 72/72, 141–143 clocks to reply |
| ARP at six clocks per bit | 23/23 at 6 Mb/s | 23/23 at 10 Mb/s |

The [CAN fixture](../fpga/arty_can.v) uses engine 2 as sender. The FPGA combines the recessive and dominant levels before driving JA3. The return passes over the HAT through BCM9, held as input, to JB3. Both monitor fields sample that same wire. Neither is a second independent bus probe. Both match the sender AND the inverse ACK mask. Mode 1 has no SN65HVD230 transceiver or differential CAN_H/CAN_L pair.

The recorded CAN ACK starts two clocks after the nominal slot boundary at 36 MHz and four clocks after it at 60 MHz. Four 60 MHz clocks equal 66.7 ns, or 3.3% of the 2 µs bit. That scale is consistent with input synchronization and registered output latency. The one-bit ACK overlaps the nominal delimiter, which sampled recessive. Both endpoints share a clock. See the [evidence review](../paper/AUDIT.md) for the counter convention.

The Pi supplies USB host cells and ARP frames by SPI. FPGA peers serialize those inputs and capture replies. Each USB run has 44 silent negatives and 28 replies, including retries and NAK. The DATA residue is `0x800d`. Each ARP run has six replies and 17 drops. The peer counted a 641-clock gap, while the RTL bench counted 640 clocks with its own sampling convention. The USB host and ARP wire peer were on the FPGA. JD was unconnected on pi3. USB enumeration, external PHYs and RJ45 operation remain untested.

The [openXC7 ARP report](../reports/board_links/builds/arty_arp_peer_result.json) gives 36 MHz and the [Vivado ARP report](../reports/board_60mhz/timing/arty_arp_timing_setup.rpt) gives 60 MHz. At six clocks per bit these yield 6 and 10 Mb/s respectively. Byte-identical ARP logs confirm invariant replies, drops and cycle counts in the tested cases. The build reports supply the rates.

The [60 MHz archive](../reports/board_60mhz/) includes all [five JSON inputs](../reports/board_60mhz/inputs/) and [six bitstream SHA-256 digests](../reports/board_60mhz/bitstreams.sha256). The `.bit` files stay outside Git. See the [hardware guide](arty.md#hardware-replay-limits) for replay requirements.

## Reproduce and export

Run from the root with the [digital suite tools](competition.md#one-command-demo). The first three commands run just these tests. `make competition` includes them.

```sh
sh verification/bench/build.sh
python3 verification/bench/links.py
python3 verification/bench/bus.py

mkdir -p build/links
python3 tools/link_image.py can --kbps 500 > build/links/can.hex
python3 tools/link_image.py usb --address 5 --endpoint 1 --first 0001020304050607 --second ffffffffffffffff > build/links/usb.hex
python3 tools/link_image.py arp --mac 02:00:00:00:00:01 --ip 192.0.2.1 > build/links/arp.hex
```

Each line is one 48-bit SPI frame, most significant bit first, from ABORT through configuration, code, SEAL and RUN. Use `--mhz 36` for CAN or USB on the new board adapter. CAN defaults to repeat mode. Add `--single` for one frame. Each example assumes the specified idle levels before RUN. Waits are bounded. At scale 10 the long input wait is about 1.12 s at 60 MHz or 1.86 s at 36 MHz. Reload after a timeout. The ARP image uses scale 9 and must be rearmed after each request.

## CAN 2.0A data-frame subset

[Receiver firmware](../tools/can_rx.py) uses P4 for RXD and drives P5 low only during ACK. TXD otherwise needs a recessive pull-up. P0 carries de-stuffed bits including SOF and CRC, with a rising strobe on P1. P2, P3 and P6 coordinate checking and abort. Treat the stream as provisional until ACK.

Engine 0 anchors its sample schedule to SOF and removes inserted bits, including a possible final stuff bit after the CRC. Engine 1 accepts standard 11-bit identifiers, data frames and DLC 0–8. It checks the format bits and requires a zero CRC-15 remainder. A dominant CRC delimiter suppresses ACK. In repeat mode, the receiver looks for ten recessive samples before listening again.

The peer computes CRC by polynomial long division, independently inserts stuff bits and checks every cycle of TXD enable and every valid de-stuffed bit. The test varies the identifier, length and payload at 125, 250 and 500 kbit/s. It injects every single CRC bit error, bad stuffing, malformed format bits, a dominant delimiter and DLC 9–15. At 500 kbit/s an additional 400 frames include bounded edge offsets of up to three clocks without cumulative drift.

This is an isolated peer experiment. The receiver has no in-frame phase resynchronization, error confinement, arbitration or full EOF validation. It cannot retract an ACK for errors after the ACK slot. The [separate transmit example](../reports/competition/frames.log) generates complete digital TXD frames. No external CAN transceiver or vehicle network was used.

## USB low-speed interrupt IN

[Endpoint firmware](../tools/usb_in.py) starts with an assigned address, endpoint and two preloaded reports of zero to eight bytes each. P0 is D− and P1 is D+ in the digital model. Idle J is `01` in P1:P0 order. P2, P3, P4 and P6 are internal coordination signals exposed on spare pads.

The compiler precomputes the exact stuffed IN token with CRC5 and the two DATA packets with CRC16. Two engines emit the synchronized data lines. The others compare the incoming token and inspect the host handshake. Missing or corrupted ACK leaves the report available for retry. Valid ACK advances DATA0 to DATA1, then subsequent polls receive NAK after the second ACK. Changing the reports requires a new image.

The peer generates tokens with a separate CRC recurrence. It checks both drive enables, cell duration, SYNC, NRZI transitions, stuffing, PID complement, CRC16 residue, payload and EOP. Responses began 140–142 clocks after the token's SE0-to-J transition at 60 MHz and 84–86 clocks at 36 MHz. The suite includes a 10 ms idle interval, damaged token CRCs, a wrong address or endpoint, wrong PIDs, SE1 and short EOP.

This assumes sparse polling and nominal timing. There is no control endpoint, bus-reset handling, enumeration, descriptor exchange, HID class driver or general USB stack. A PC cannot enumerate this image. Test with a controlled digital host peer.

## 10 Mb/s Ethernet ARP

[ARP firmware](../tools/arp10.py) handles one minimum-size broadcast Ethernet/IPv4 ARP request for a configured local IP. P5 frames the 72-byte input starting on the first preamble bit. P4 carries aligned Manchester cells at six clocks per bit. A zero is `111000` and a one is `000111`. The receiver samples the second half only. It assumes a recovered phase and a continuous valid signal through the frame. It checks the frame boundary but does not validate every transition or internal valid glitch.

Engine 0 holds the sender hardware address and queues the sender IPv4 address. Engine 1 checks the incoming CRC-32 residue and computes a new FCS over the outgoing bytes. Engines 2 and 3 check the preamble, SFD, destination, target IP, EtherType and ARP format, then serialize the reply. P7 enables transmission. While enabled, combine NRZ data P2 with phase P3 using an external XOR to form Manchester. P0, P1 and P6 are coordination pads.

The two [logged examples](../reports/competition/links.log) use the same program. Requests from 192.0.2.165 and 192.0.2.250 produce different destination MACs, target addresses and FCS bytes. All replies began 640 clocks after RX ended and lasted 3,456 clocks. The peer checks every half-cell, decodes every byte and recomputes the FCS with zlib. Negative cases include all 32 FCS bit flips, changed headers with recomputed FCS, damaged preambles and early or late frame endings.

An extended input initially left the CRC engine waiting after the other engines halted. The coordinator now waits for residue processing before signaling a drop. The regression checks release and halt on all 96 cases. There is no PHY, link negotiation, autonomous clock recovery, general packet receive queue, IP, ICMP or TCP implementation.

## Arty A7-35T test adapter

`make arty-bus` runs both new suites and builds `build/arty_bus/omega-arty-bus.bit` with the [Arty toolchain](arty.md#reproduce-locally). The [wrapper](../fpga/arty_bus.v) uses a 900 MHz PLL VCO divided by 25. Its [route summary](../reports/competition/arty-bus.json) reports 47.83 MHz estimated maximum at a 36 MHz target. The router warns about incomplete clock delays. A [clean rebuild](../reports/competition/arty-bus-rebuild.log) produced identical FASM and configuration frames. The two bitstream files differ only in four timestamp bytes in the header. Compare the configuration hashes when rebuilding. The [wrapper test](../verification/bench/bus.py) uses Icarus source simulation and a mock Pi GPIO transcript. No physical trial has been recorded for this bitstream.

JA1–4 use the existing mode 0 SPI mapping. JA7 arms the design. Set JA8 while disarmed and keep it stable through the run. All JD pins release on disarm.

| JA8 | JD1 | JD2 | JD3 | JD4 |
|---|---|---|---|---|
| Low for CAN | RXD input | TXD output, idle high | De-stuffed data | Strobe |
| High for USB | D− digital I/O | D+ digital I/O | TX enable | Reports exhausted |

Use the [constraint file](../fpga/arty_bus.xdc) and verify the actual wiring. Use isolated, compatible digital peers or suitable transceivers. Do not connect JD directly to CAN_H/CAN_L, a USB connector or Ethernet wiring. For CAN, keep TXD recessive while the FPGA is unconfigured or disarmed. The original 25 MHz link and veto images use different pin assignments.

```sh
python3 tools/arty_bus.py can --kbps 500
python3 tools/arty_bus.py usb
```

These commands only print the SPI image metadata. On a verified Pi setup with the new bitstream already loaded, adding `--pi` uses lgpio on BCM 8/10/9/11, 19 and 21. The [loader](../tools/arty_bus.py) sends the selected default image, waits one second after RUN, reads engine status and disarms. Start external traffic after RUN. A healthy engine status alone cannot verify a transfer. Save an independent peer capture of RXD and TXD, or both USB data lines and TX enable, alongside the image hashes.

## Protocol references

- [Bosch CAN specification, Part A](https://www.newelec.co.za/wp-content/uploads/2017/05/CAN-specifications-v2_00.pdf)
- [USB 2.0 specification, chapters 7 and 8](https://www.usb.org/document-library/usb-20-specification)
- [IEEE Std 802.3-2022, clause 3, Ethernet MAC frame format](https://standards.ieee.org/ieee/802.3/10422/)
- [RFC 826, Ethernet Address Resolution Protocol](https://www.rfc-editor.org/rfc/rfc826.html)
