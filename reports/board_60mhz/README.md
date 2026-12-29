# Arty A7-35T at 60.0 MHz

The frozen Omega core (`554737d`) ran five workloads on the Arty A7-35T at `ps1.fpgas.online`, node `pi3`. All **182 records met the runner criteria**, including rejection and fault tests. The sixth build, `arty_bus`, has timing evidence only. JD was unconnected on pi3.

## Timing

The target was an XC7A35T-CSG324-1 (IDCODE `0x362d093`). Vivado 2026.1 Enterprise ran on an Ubuntu 24.04 x86-64 host under a 60-day evaluation license. The [wrappers](wrappers/) multiply the board's 100 MHz clock by nine and divide by 15. This gives **60.0 MHz for every run in this archive**. Some wrapper comments retain the earlier clock values. The PLL parameters and [clock summaries](timing/) give the implemented settings.

| Build | Earlier openXC7 estimate (MHz) | Vivado estimate (MHz) | Setup (ns) | Hold (ns) | Inputs / outputs without delays |
|---|---:|---:|---:|---:|---:|
| [Bus](timing/arty_bus_timing_setup.rpt) | 47.83 | 60.08 | +0.021 | +0.036 | 7 / 9 |
| [Link](timing/arty_link_timing_setup.rpt) | 50.05 | 60.50 | +0.138 | +0.015 | 10 / 9 |
| [CAN](timing/arty_can_timing_setup.rpt) | 48.89 | 60.63 | +0.174 | +0.061 | 8 / 7 |
| [Veto](timing/arty_veto_timing_setup.rpt) | 44.42 | 61.37 | +0.372 | +0.024 | 6 / 5 |
| [ARP](timing/arty_arp_timing_setup.rpt) | 41.99 | 61.81 | +0.487 | +0.021 | 5 / 5 |
| [USB](timing/arty_usb_timing_setup.rpt) | 41.77 | 62.21 | +0.591 | +0.024 | 5 / 5 |

The earlier builds targeted [25 MHz](../board/) for link and veto and [36 MHz](../board_links/) for the other fixtures. The Vivado frequency estimates use `1000 / (1000/60 − setup slack in ns)`. The 62.21 MHz USB figure is a projection. The build record reports zero errors and zero critical warnings.

All six builds met internal timing. Each `check_timing` summary reports zero for `no_clock`, `constant_clock`, `pulse_width_clock`, `unconstrained_internal_endpoints`, `multiple_clock`, `generated_clocks`, `loops`, `partial_input_delay`, `partial_output_delay` and `latch_loops`.

The last column gives `no_input_delay` and `no_output_delay`. The [constraints](xdc/) cover the source clock and pin assignments. External delays for Pmod I/O, A9 UART and LED pins are unspecified. The [core](../../src/project.v) samples external data and host signals through two flip-flops. Some wrappers use raw arm or chip-select for output gating. These internal results leave connector timing unverified.

## Measurements

| Workload and raw log | Cases | Observations |
|---|---:|---|
| [UART to SPI](pi3-link-60mhz.jsonl) | 30/30 | 26 accepted, four rejected with `0x9bbd0050`. Pi UART on A9 via `/dev/ttyUSB1` and host SPI on JA1–4. The FPGA read back its JD pads. |
| [Concurrent veto](pi3-veto-60mhz.jsonl) | 18/18 | Clean, veto and re-armed transfer at six rates from 57.6 kbaud to 1 Mbaud. The Pi drove UART and host SPI. The I²C target, SPI controller and P7 monitor shared the FPGA. |
| [CAN Mode 1](pi3-can-60mhz.jsonl) | 39/39 | 16 ACKs and 23 silent cases at 500 kbit/s, including all 15 single CRC-bit inversions. Single-ended JA3 → BCM9 → JB3 copper return. |
| [USB low-speed interrupt IN](pi3-usb-60mhz.jsonl) | 72/72 | Four images at 1.5 Mb/s, 44 silent inputs, 12 DATA0, eight DATA1 and eight NAK responses. Turnaround 141–143 clocks with zero sampled glitches or alignment errors. |
| [Ethernet ARP](pi3-arp-60mhz-10mbps.jsonl) | 23/23 | Six 72-byte replies with verified FCS across two MAC/IP identities, 17 silent cases. Gap 641 clocks, output 576 bits in 3,456 clocks. |

**UART.** The [runner](scripts/pi3_link_60.py) accepted either a valid CRC pair or the specified rejection for five requests above the nominal 1.25 Mbaud bound. It observed acceptance at 1.260 Mbaud and rejection at 1.275–2.0 Mbaud. FT2232H wire baud was not independently scoped. Divisor rounding alone does not explain the crossing. All 12 pattern and injection trials at 1 Mbaud and the final 115,200 baud transfer passed.

**Veto.** All six faults gave `0x20000054` and trace `0x2c180613` (cause 2, engine 3, PC 6). Both transfers were active at IRQ count 82 on the I²C-active counter. SPI returned `0xa5c325` and I²C delivered the expected byte. The maximum SCL gap was 303 clocks. P7 never drove a forbidden high. The runner disarmed between trials.

**CAN.** The FPGA resolved the sender and ACK before driving JA3. BCM9 remained an input. Both return fields sampled the same conductor and matched `sent & ~ack`. ACK lasted 120 clocks and began four clocks into the slot (66.7 ns, 3.3% of a 2 µs bit). It overlapped the nominal delimiter, which sampled recessive. Both endpoints shared a clock. No differential CAN transceiver or CAN_H/CAN_L link was used.

**USB and ARP.** Both used digital peers inside the FPGA. The Pi decoded USB line cells, including retry after a bad ACK and data CRC residue `0x800d`. USB PHY, PC enumeration, Ethernet PHY, RJ45 and clock recovery were outside these experiments. At six clocks per bit, the [36 MHz build](../board_links/builds/arty_arp_peer_result.json) gives 6 Mb/s and the [60 MHz build](timing/arty_arp_timing_setup.rpt) gives 10 Mb/s. The [earlier ARP log](../board_links/pi3-arp-36mhz.jsonl) and this one are byte-identical. The recorded outputs and cycle counts were invariant at this ratio. Clock settings come from the reports.

## Archive and replay

- [bitstreams.sha256](bitstreams.sha256) records full SHA-256 digests for all six images. The roughly 2.1 MB `.bit` files stay outside Git. The five [programming logs](flash/) record 100% SRAM loading and DONE on the XC7A35.
- [inputs/](inputs/) contains the five JSON files read by the [runners](scripts/). Each runner opens its input and writes a new log relative to its working directory. For hardware replay, use a separate working directory with copies of these inputs and verify the external images first. Never run a writer in this archive.
- The [offline audit](../../paper/audit.py) checks the manifest, digest syntax and filenames, 69 firmware stream CRCs, the peer cases and timing reports. It does not program hardware. An agent assisted with wrapper adaptation, build automation, board scripting and verification. The operator restored the node and returned the GPIO lines to input after the runs.

Run from the repository root.

```sh
(cd reports/board_60mhz && shasum -a 256 -c evidence.sha256)
python3 paper/audit.py
```

If all six external images are available, run the following from the repository root with `BIT_DIR` set to their directory.

```sh
manifest="$PWD/reports/board_60mhz/bitstreams.sha256"
(cd "${BIT_DIR:?set BIT_DIR to the image directory}" && shasum -a 256 -c "$manifest")
```
