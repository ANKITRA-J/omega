# Physical Ethernet PHY and Onboard SPI Flash Trials

This archive records **real off-FPGA physical interface trials** on the unmodified frozen Omega core (`554737d`) hosted on Digilent Arty A7-35T (`XC7A35T-CSG324-1`, IDCODE `0x362d093`) boards at `ps1.fpgas.online`. Both bitstreams were built locally with Apio `openXC7` + `oss-cad-suite` at **36.0 MHz** (separate from the `182/182` 60.0 MHz Vivado campaign in [`../board_60mhz/`](../board_60mhz/)). An agent assisted with wrapper authoring, simulation, board scripting and archiving.

## Summary

| Physical target | Node | Interface & path | Result |
|---|---|---|---|
| **10BASE-T Ethernet ARP** (`eth_arp_pi7_v2.jsonl`, `eth_arp_pi7_v2.pcap`) | `pi7` | Arty RJ45 ↔ **TI DP83848J** (`0x2000:0x5c90`, 10BASE-T FD) ↔ Cat5e/6 patch cable ↔ **ASIX AX88179** USB-Ethernet NIC (`eth-fpga`, `10 Mb/s`) | **10/10** raw Ethernet cases (`4` valid replies from distinct MAC/IPs + `6` silent negatives), **`arping` 1/1 (`1.134 ms`)**, and Linux kernel `ping` populated **`192.0.2.1 lladdr 02:00:00:00:00:01 REACHABLE`**. |
| **16 MB SPI Flash IC** (`qspi_final.jsonl`) | `pi3` | Arty PCB soldered **Micron `N25Q128_3V`** (128 Mb) via `STARTUPE2` `CCLK`, `qspi_cs`, `qspi_dq[0..1]` (`WP#`/`HOLD#` held high; read-only) | **4/4** read-only checks straight from Omega's 512-word trace SRAM: **20-byte `RDID` (`0x20ba18...`)** matching `openFPGALoader`, **JESD216 `SFDP` header (`"SFDP"`)**, **`RDSR` (`0x00`)**, and **`CS#`-high control (`0` active edges)**. |

## Bitstreams and Timing (`openXC7`, `xc7a35tcsg324-1`)

Binaries (~2.1 MB) stay outside Git; full digests are in [`bitstreams.sha256`](bitstreams.sha256):

| Image | SHA-256 | Target | Achieved | Log |
|---|---|---:|---:|---|
| `eth_v2/omega-arty-eth-arp.bit` | `1189bc4cabefbd38b18a285316d12a3e50b5f2d7562afe4a174513b17f7bafd6` | `36.00 MHz` | `39.78 MHz` (`--seed 2`) | [`timing/arty_eth_arp_route.log`](timing/arty_eth_arp_route.log) |
| `qspi/omega-arty-qspi.bit` | `1dfb9a9dcaa60b3c5a7ed8e9ead130a2d59009a07e33aad1089b09803c9be990` | `36.00 MHz` | `44.04 MHz` | [`timing/arty_qspi_route.log`](timing/arty_qspi_route.log) |

As with earlier `openXC7` Arty builds, `nextpnr-xilinx` warns that it has no measured clock delays for the `xc7a50t` clock tree, and external Pmod/MII/QSPI pad delays remain unconstrained.

## 1. Real 10BASE-T Ethernet ARP (`pi7`, `eth-fpga`)

### Wrapper boundary (what is in Omega vs the FPGA shim)

- **Inside unmodified Omega (`554737d`, [`arp_image.hex`](arp_image.hex)):** preamble/SFD check, broadcast destination check, EtherType `0x0806`, ARP hardware/protocol/length/opcode checks, target IPv4 match (`192.0.2.1`), CRC-32 residue check, requester-specific reply construction (`02:00:00:00:00:01`), and outgoing **CRC-32 FCS computation**.
- **Inside [`wrappers/arty_eth_arp.v`](wrappers/arty_eth_arp.v) (zero ARP/MAC/IP/CRC logic):**
  - `PLLE2_BASE` (`900 MHz` VCO): `36.0 MHz` fabric clock + `25.0 MHz` `eth_ref_clk` for the DP83848J PHY.
  - Clause 22 MDIO initializer: reads `PHYID1`/`PHYID2` (`0x2000:0x5c90` at PHY address `1`), writes `ANAR = 0x0061` (10BASE-T FD/HD so `eth_rx_clk`/`eth_tx_clk` run at `2.5 MHz`, oversampled in the single `36 MHz` domain), restarts auto-negotiation (`BMCR = 0x1200`), and polls `BMSR`/`ANLPAR`/`PHYSTS` (`0x786d`, `0xc5e1`, `0x0117` — link up, auto-neg complete, 10BASE-T FD).
  - Dumb MII↔Manchester 72-byte CDC buffers (because `tools/arp10.py` speaks 6 clk/bit single-wire `P4`/`P5` and `P2^P3`/`P7` rather than 4-bit MII nibbles):
    - **RX:** standard IEEE 802.3 Clause 22 SFD lock (`0x5 → 0xD` nibble delimiter), normalizes bytes `0..7` to `55 55 55 55 55 55 55 d5`, captures the raw 64-byte frame+FCS verbatim into `rx_buf[8..71]`, and hands only 72-byte frames (skipping oversized background DHCP/mDNS traffic on `eth-fpga`) to Omega.
    - **TX:** captures Omega's raw `576` decoded bits verbatim on `P7` (`oe_err = 0`, `phase_err = 0`, `manch_err = 0`) and shifts them low-nibble-first onto `eth_txd[3:0]`/`eth_tx_en` on the falling edge of `eth_tx_clk`.

### First-run physical finding (kept in archive)

The first live run ([`eth_arp_pi7_v1_nibble_shift.jsonl`](eth_arp_pi7_v1_nibble_shift.jsonl)) established 10BASE-T link-up immediately (`link=True`, `speed=10Mb/s`) but showed two real-world wire behaviors:
1. On four frames, the DP83848J delivered an **odd number of preamble nibbles** (`rx_len=71`, byte 7 = `0xfd` instead of `0xd5`), shifting the entire frame by 4 bits. Adding standard IEEE 802.3 `0x5 → 0xD` SFD locking fixed it completely (`eth_arp_pi7_v2.jsonl`).
2. `pi7`'s OS emitted background DHCP/mDNS broadcasts (`191 B`, `331 B`) on `eth-fpga` while the single-shot arm was open (`rx_len=76`, `rx_ovf=True`). Gating the single-shot arm on `rx_cur_idx == 72 && !rx_ovf && !rx_hi_nib` kept background frames from consuming the arm.

An intermediate `v2` route at default seed `1` missed `36.00 MHz` (`35.86 MHz`); re-routing the identical synthesized netlist with `--seed 2` closed at `39.78 MHz`.

### Passing results ([`eth_arp_pi7_v2.jsonl`](eth_arp_pi7_v2.jsonl), [`eth_arp_pi7_v2.pcap`](eth_arp_pi7_v2.pcap))

- **4/4 valid raw ARP requests** (`00:05:1b:b0:46:51` / `192.0.2.10`, `00:11:22:33:44:55` / `192.0.2.165`, `aa:00:bb:11:cc:22` / `192.0.2.250`, `02:ca:fe:00:12:34` / `192.0.2.200`): exact 72-byte reply including recomputed CRC-32 FCS accepted by the ASIX AX88179 NIC and captured by `tcpdump` (~`0.55 ms` round trip on the wire). Every reply had `gap_clk = 641`, `tx_clk = 3456`, `tx_bits = 576`, `oe_err = phase_err = manch_err = 0`.
- **6/6 negative raw frames silent** (`neg_wrong_ip` `192.0.2.99`, `neg_ethertype_ipv4` `0x0800`, `neg_bad_opcode` `2`, `neg_unicast_dst`, `neg_bad_ptype` `0x86dd`, `neg_bad_hlen` `5`): all six delivered intact (`rx_len = 72`) into Omega and produced `saw_tx = False`, `tx_bits = 0`, zero wire replies.
- **`sudo arping -c 1 -w 2 -I eth-fpga 192.0.2.1`:** `Unicast reply from 192.0.2.1 [02:00:00:00:00:01] 1.134ms` (`rc=0`).
- **Linux kernel ARP resolution (`ping -c 1 -I eth-fpga 192.0.2.1`):** `ip neigh show dev eth-fpga` reported **`192.0.2.1 lladdr 02:00:00:00:00:01 REACHABLE`** (`saw_tx=True`, `gap=641`, `tx_bits=576`).

**Scope limits:** One-request-per-load (the host reloads `arp_image.hex` and re-arms between probes). No IP, ICMP, TCP, or DHCP responder exists. Ethernet runs at `10BASE-T` via the dumb `36 MHz` MII↔Manchester CDC buffer, not direct raw MII pins on the ASIC. Background `>72 B` frames are skipped by the bridge length gate.

## 2. Onboard Micron `N25Q128_3V` SPI Flash (`pi3`)

[`wrappers/arty_qspi.v`](wrappers/arty_qspi.v) is a pure pin passthrough with zero SPI or flash logic: Omega `P0` → `qspi_dq0`, `P1` → `STARTUPE2.USRCCLKO`, `P2` ← `qspi_dq1`, `P3` → `qspi_cs`, with `WP#`/`HOLD#` (`qspi_dq2`/`qspi_dq3`) held high. All commands are strictly read-only.

On the first attempt without preamble clocks, `STARTUPE2` swallowed the initial `CCLK` edges after configuration (documented Xilinx UG470 behavior) and `MISO` read `0xff`. Adding 8 dummy clocks with `CS#` held high before asserting `CS#` resolved it immediately.

Decoded directly from Omega's on-chip 512-word trace SRAM ([`qspi_final.jsonl`](qspi_final.jsonl)):

| Image | MOSI (hex) | MISO (hex) | Interpretation |
|---|---|---|---|
| [`qspi_rdid20.hex`](qspi_rdid20.hex) | `9f 00 ...` (21 B) | `ff 20 ba 18 10 00 00 23 53 51 45 19 00 08 00 37 09 10 15 12 6b` | Matches independent `openFPGALoader -b arty --dump-flash` detection: **`JEDEC ID: 0x20ba18` (`micron N25Q128_3V 256 sectors size: 128Mb`)**. |
| [`qspi_sfdp.hex`](qspi_sfdp.hex) | `5a 00 00 00 00 ...` (21 B) | `ff ff ff ff ff 53 46 44 50 05 01 01 ff 00 05 01 10 30 00 00 ff` | JESD216 **`"SFDP"`** (`53 46 44 50`), rev `1.5`, 1 parameter header, JEDEC Basic Flash Parameter Table pointer `0x000030`. |
| [`qspi_rdsr.hex`](qspi_rdsr.hex) | `05 00 00` (3 B) | `ff 00 00` | Status register `0x00` (WIP=0, WEL=0, BP=0). |
| [`qspi_neg_cs.hex`](qspi_neg_cs.hex) | *(empty)* | *(empty)* | `CS#` held high → `0` active `SCK` edges. |

*(Sector 0 at `0x000000` was blank `0xff` in both Omega's read test and `openFPGALoader`'s 16-byte reference dump.)*

## Cleanup and Verification

After each run, temporary directories (`/tmp/omega-phy`) were removed and `eth-fpga`/`eth1` were flushed and brought back down on `pi7` and `pi3`. Verify the archive offline from the repository root:

```sh
(cd reports/board_phy && shasum -a 256 -c evidence.sha256)
```
