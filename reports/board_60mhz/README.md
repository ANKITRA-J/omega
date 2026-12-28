# Physical Arty A7-35T Runs at Full 60.0 MHz (Vivado 2026.1)

These logs record live **60.0 MHz** execution of the unmodified frozen Omega core (`554737d`) on `xc7a35tcsg324-1` (`idcode 0x362d093`) on `ps1.fpgas.online` node `pi3` (SSH port `10322`).

Whereas `openXC7` topped out at `41.77–50.05 MHz` (requiring `25 MHz` for `reports/board/` and `36 MHz` for `reports/board_links/`), **AMD Vivado 2026.1** (Enterprise 60-day evaluation license on an ephemeral Ubuntu 24.04 `x86_64` host) closed **all six** wrappers above **60.0 MHz** using the 100 MHz E3 oscillator with a 900 MHz PLL VCO divided by 15 (`MULT=9, DIVIDE=15`, exact **`60.0 MHz`**). Zero RTL files under `src/` or `spec/` were modified. An AI agent assisted with wrapper adaptation, build automation, board scripting, and offline verification.

## Timing closure (Vivado 2026.1, `xc7a35tcsg324-1`, 60.0 MHz target)

| Build | `openXC7` Fmax (comparison) | Vivado 2026.1 Fmax | Setup WNS | Hold WHS | Bitstream SHA-256 (in `bitstreams.sha256`) |
|---|---:|---:|---:|---:|---|
| `arty_bus` (`wrappers/arty_bus_60.v`) | 47.83 MHz | **60.08 MHz** | `+0.021 ns` | `+0.036 ns` | `44f692a8…` (timing-only; `JD` unconnected on `pi3`) |
| `arty_link` (`wrappers/arty_link_60.v`) | 50.05 MHz | **60.50 MHz** | `+0.138 ns` | `+0.015 ns` | `7d90197d…` |
| `arty_can` (`wrappers/arty_can_60.v`, Mode 1) | 48.89 MHz | **60.63 MHz** | `+0.174 ns` | `+0.061 ns` | `01254803…` |
| `arty_veto` (`wrappers/arty_veto_60.v`) | 44.42 MHz | **61.37 MHz** | `+0.372 ns` | `+0.024 ns` | `b6cfada8…` |
| `arty_arp` (`wrappers/arty_arp_60.v`) | 41.99 MHz | **61.81 MHz** | `+0.487 ns` | `+0.021 ns` | `9c240994…` |
| `arty_usb` (`wrappers/arty_usb_60.v`) | 41.77 MHz | **62.21 MHz** | `+0.591 ns` | `+0.024 ns` | `91646232…` |

All six builds finished with `0` errors and `0` critical warnings. Full setup, hold, and utilization reports are archived in `timing/`.

## Live `pi3` hardware results (182/182 OK, 0 failures)

| Workload | Clock & line rate | Signal path on `pi3` | Cases | Result | Raw log |
|---|---|---|---:|---|---|
| UART→SPI burst & cliff | **60.0 MHz**, `57.6k–2.0M` baud (1.0 Mbaud fault patterns) | Real `/dev/ttyUSB1` (`A9`) + `JA1–4` (`JD` unconnected on `pi3`) | 30 | **30/30 OK** (`26` PASS + `4` expected `0x9bbd0050` REJECT) | `pi3-link-60mhz.jsonl` |
| 4-engine concurrent veto | **60.0 MHz**, `57.6k–1.0M` baud | Real `/dev/ttyUSB1` + `JA1–4`, on-FPGA I²C/SPI/P7 peer | 18 | **18/18 PASS** (`clean`, `veto`, `recovery` × 6 rates) | `pi3-veto-60mhz.jsonl` |
| CAN 2.0A RX+ACK | **60.0 MHz**, `500 kbit/s` (`120` clk/bit) | Off-chip HAT wire loopback: `JA3` (`A11`) → `BCM 9` → `JB3` (`D15`), `BCM 9` kept input | 39 | **39/39 PASS** | `pi3-can-60mhz.jsonl` |
| USB LS interrupt IN | **60.0 MHz**, `1.5 Mb/s` (`40` clk/bit) | On-FPGA digital host peer (`JD` unconnected on `pi3`); raw NRZI cells decoded on Pi | 72 (4 images) | **72/72 PASS** | `pi3-usb-60mhz.jsonl` |
| Ethernet ARP | **60.0 MHz**, **full `10.0 Mb/s`** (`6` clk/bit) | On-FPGA digital wire peer (`JD` unconnected on `pi3`); full 72-byte frame loaded/captured via Pi | 23 (2 MAC/IPs) | **23/23 PASS** | `pi3-arp-60mhz-10mbps.jsonl` |

Note: `pi3-arp-60mhz-10mbps.jsonl` matches `reports/board_links/pi3-arp-36mhz.jsonl` byte-for-byte (`dd130f9e…`) because the unmodified `tools/arp10.py` state machine emits identical cycle counts (`gap=641`, `txclk=3456`, `bits=576`) and identical 72-byte replies — now running at full **`10.0 Mb/s`** (`60.0 MHz`) instead of scaled `6.0 Mb/s` (`36.0 MHz`).

## Honest scope and limitations

- **UART→SPI burst & 1.25 Mbaud cliff (`arty_link_60.v`):** Theoretical `E1` bound is `60 MHz / 48 = 1,250,000` baud. Requested `1,260,000` passed while `1,275,000–2,000,000` rejected with `0x9bbd0050` — consistent with Linux `ftdi_sio` FT2232H fractional baud quantization (`3 MHz / (n + m/8)` snaps `1.26M` below and `1.275M` above `1.25M`, though the actual wire baud was not independently scoped). All 12 pattern/fault-injection trials at `1,000,000` baud and `115,200` recovery passed.
- **4-engine concurrent veto (`arty_veto_60.v`):** Across `57.6k, 115.2k, 230.4k, 460.8k, 921.6k, 1.0M` baud, all 6 vetoes asserted `st=0x20000054`, `cause=2, eng=3`, `irq=1` at `cyc=82`, `conc=(1,1)`, `spi=0xa5c325`, exact I²C payload, `gap=303`, and `forb=0`. I²C/SPI/P7 peers reside in the same FPGA fabric.
- **CAN 2.0A Mode 1 (`arty_can_60.v`):** Real off-chip copper path `JA3` → `BCM 9` → `JB3` on `pi3`, `width = 120` clocks exact on all 16 valid frames (DLC 0–8, both stuff polarities, tail stuff bit after CRC, `0x123 "hello"`, `0x000`, `0x7ff`, `0x457` DLC 8, and 2 recoveries), silent (`width = 0`) on all 23 negative cases (all 15 CRC-15 flips, bad stuff bits, dominant delimiter, format bits `001`/`010`/`100`, DLC 9 and 15), wired-AND confirmed (`returned_a == returned_b == sent & ~ack`). No external CAN transceiver (`SN65HVD230`), differential `CAN_H`/`CAN_L` wiring, or vehicle network was used.
- **USB LS interrupt IN (`arty_usb_peer_60.v`):** On-FPGA digital host peer (`JD` unconnected on `pi3`). 44 silent invalid/unmatched tokens and 28 valid `DATA0`/`DATA1`/`NAK` polls incl. bad-ACK `0xc2` retry, turnaround `141–143` clocks, `0` glitches, `0` alignment errors, CRC-16 residue `0x800d`. No USB PHY, connector, or PC enumeration was tested.
- **10.0 Mb/s Ethernet ARP (`arty_arp_peer_60.v`):** On-FPGA digital wire peer (`JD` unconnected on `pi3`). All 6 valid replies across 2 MAC/IP identities match expected headers and `zlib.crc32` FCS (`gap = 641`, `tx_clk = 3456`, `tx_bits = 576`, `phase_err = 0`, `manch_err = 0`); all 17 negative cases stay silent. No Ethernet PHY, RJ45 magnetics, or clock recovery was tested.
- **Toolchain & cleanup:** Bitstreams were compiled with Vivado 2026.1 (Enterprise 60-day evaluation license; `openXC7` cannot close 60 MHz on `xc7a35t-1`). `pi3` was restored afterward (`~/omega60` and `~/omega60b` deleted, `BCM 8,9,10,11,19,21` returned to input).

## Verify checksums

```sh
cd reports/board_60mhz
shasum -a 256 -c evidence.sha256
```

All five `flash/*.log` files confirm `Load SRAM: 100.00%` and `ir: 1 isc_done 1 isc_ena 0 init 1 done 1` on `xc7a35`.
