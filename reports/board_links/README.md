# Physical Arty A7-35T Runs: CAN 2.0A, USB Low-Speed, and Ethernet ARP

These logs record live runs of the three interactive link workloads (`tools/can_rx.py`, `tools/usb_in.py`, and `tools/arp10.py`) on the unmodified frozen Omega core (`554737d`) synthesized to `xc7a35tcsg324-1` (`idcode 0x362d093`) on `ps1.fpgas.online` node `pi3` (SSH port `10322`).

All three wrappers use the 100 MHz E3 oscillator with a 900 MHz PLL VCO divided by 25 (**36 MHz** fabric clock). No RTL under `src/` or `spec/` was modified. An AI agent assisted with wrapper generation, simulation, board scripting, and offline verification.

## Summary

| Workload | Bitstream SHA-256 | openXC7 Fmax (36 MHz target) | Signal path on `pi3` | Cases | Result | Raw log |
|---|---|---:|---|---:|---|---|
| CAN 2.0A RX+ACK (`500 kbit/s`) | `595bb2fd…` (`fpga/arty_can.v`, Mode 1) | 48.89 MHz | Off-chip HAT wire loopback: `JA3` (`A11`) → `BCM 9` → `JB3` (`D15`), `BCM 9` kept input | 17 + 25 = 42 | **42/42 PASS** | `pi3-can-mode1.jsonl`, `pi3-can-mode1-sweep.jsonl` |
| USB LS interrupt IN (`1.5 Mb/s`) | `03a8cc55…` (`wrappers/arty_usb_peer.v`) | 41.77 MHz | On-FPGA digital host peer (`JD` is unconnected on `pi3`); raw NRZI cells returned to Pi | 72 (4 images) | **72/72 PASS** | `pi3-usb-ls.jsonl` |
| Ethernet ARP (scaled **`6.0 Mb/s`** at 36 MHz) | `aba9bf72…` (`wrappers/arty_arp_peer.v`) | 41.99 MHz | On-FPGA digital wire peer (`JD` is unconnected on `pi3`); full 72-byte frame loaded/captured via Pi | 23 (2 MAC/IPs) | **23/23 PASS** | `pi3-arp-36mhz.jsonl` |

Total: **137/137 PASS, 0 failures**.

## Honest scope and limitations

- **CAN 2.0A Mode 1 (`fpga/arty_can.v`):** Uses real off-chip copper between `JA3` (`miso`) and `JB3` (`hat_rx`) through the Pi Pmod HAT (`BCM 9`, held as input). Omega Engine 2 transmits the CAN frame on `P7`; unmodified Engines 0 and 1 receive `P4` from `JB3` and pull `P5` low strictly during the ACK slot (`width = 72` clocks at 36 MHz). Every capture confirms wired-AND bus resolution (`returned_a == returned_b == sent & ~ack`), zero illegal/overlap/overflow flags, and exact de-stuffed bits. No external CAN transceiver (`SN65HVD230`), differential `CAN_H`/`CAN_L` wiring, arbitration, or vehicle network was used.
- **USB Low-Speed interrupt IN (`wrappers/arty_usb_peer.v`):** `Arty JD` is unconnected on `pi3`, so an on-FPGA host peer drives `P0` (`D-`) and `P1` (`D+`) with raw 2-bit NRZI cell streams supplied by the Pi (including invalid CRC-5, wrong address/endpoint, bad PID, SE1 glitch, and short EOP tokens). No protocol decode occurs in the wrapper; all raw captured cells are shifted back to the Pi and decoded independently (SYNC, NRZI, bit unstuffing, PID complement, CRC-16 residue `0x800d`, EOP, and turnaround `85–87` clocks). No USB PHY, differential connector, enumeration, or host OS driver stack was tested.
- **Ethernet ARP (`wrappers/arty_arp_peer.v`):** `openXC7` does not close 60 MHz on `xc7a35t` (estimated ~42–49 MHz), so the unmodified `tools/arp10.py` image ran at **36 MHz** (`6` clocks/bit = **`6.0 Mb/s` scaled**, vs `10.0 Mb/s` at `60 MHz` in RTL simulation). The Pi transmits complete 72-byte Ethernet requests over SPI (`select=1`); an on-FPGA wire peer serializes ideal Manchester (`0`=`111000`, `1`=`000111`) with optional length stretch (`-48, -1, +1, +48` clocks), verifies `P3` phase and `P2^P3` Manchester encoding every cycle, and returns the raw 72-byte reply for independent header and `zlib.crc32` FCS checking on the Pi. Every valid reply showed `gap = 641` clocks, `tx_clk = 3456`, `tx_bits = 576`, `phase_err = 0`, `manch_err = 0`. No Ethernet PHY, RJ45 magnetics, or clock recovery was tested.
- **Clocking note:** `nextpnr-xilinx` emits the standard `xc7a50t` incomplete clock-delay warning recorded in `builds/*_result.json`.
- **Host transport:** `pi3` exposes no `/dev/spidev*` device, so all scripts use userspace `lgpio` bit-banged SPI Mode 0 on `BCM 8/10/9/11` plus `JA7` (`BCM 19`, `arm`) and `JA8` (`BCM 21`, `select`). `pi3` was restored afterward (`~/omega` removed and `BCM 8,9,10,11,19,21` returned to input).

## Case breakdown

- **`pi3-can-mode1.jsonl` (17/17):** 5 valid (`0x123 "hello"`, `0x000` DLC 0, `0x7ff` DLC 0, `0x457` DLC 8, `0x009` tail stuff bit after CRC), 11 silent negatives (CRC flips at bits 0/7/14, bad stuff bits of both polarities, dominant delimiter, format bits `001`/`010`/`100`, DLC 9 and 15), and 1 recovery valid frame (`0x457 "recovery"`).
- **`pi3-can-mode1-sweep.jsonl` (25/25):** DLC 0–8 (9 valid frames), all 15 single-bit CRC-15 flips (15 silent negatives), and 1 recovery valid frame (`0x55a "OMEGA!"`).
- **`pi3-usb-ls.jsonl` (72/72):** 4 endpoint images (`addr5/ep1`, `addr127/ep15`, `addr1/ep1`, `addr63/ep7`). Per image: 11 silent invalid/unmatched tokens (5 CRC-5 flips, wrong addr, wrong EP, OUT PID `0xe1`, bad PID `0x79`, SE1 glitch, short EOP) plus 7 interactive polls (`DATA0` no-ACK, `DATA0` bad-ACK `0xc2` retry, `DATA0` valid ACK `0xd2`, `DATA1` no-ACK, `DATA1` valid ACK `0xd2`, and two `NAK`s).
- **`pi3-arp-36mhz.jsonl` (23/23):** Two MAC/IP identities (`02:00:00:00:00:01` / `192.0.2.1` and `0a:57:c4:31:ff:f0` / `198.51.100.253`), 6 requester-specific 72-byte replies (including recovery), 8 wrong header fields with recomputed valid FCS, bad preamble/SFD, bad FCS flips at bits 0/19/31, and 4 frame-length stretch rejections (`-48, -1, +1, +48` clocks).

## Verify checksums and decode independently

```sh
cd reports/board_links
shasum -a 256 -c evidence.sha256
```

All three `flash/*.log` files confirm `Load SRAM: 100.00%` and `ir: 1 isc_done 1 isc_ena 0 init 1 done 1` on `xc7a35`.
