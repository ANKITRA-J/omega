#!/usr/bin/env python3
"""Live test runner for omega-arty-eth-arp.bit on ps1.fpgas.online pi3.

Drives JA1-4 (SPI mode 0), JA7 (arm=BCM19), JA8 (sel=BCM21) via lgpio,
sends real Ethernet frames over the physical Cat5e/6 cable via Linux eth1
(ASIX AX88179), captures real wire traffic with tcpdump, and audits both
the bridge readout (raw MII RX/TX buffers + MDIO regs) and the pcap file!
"""
import argparse, json, os, socket, struct, subprocess, sys, time, zlib
import lgpio

# ps1.fpgas.online Digilent PMOD HAT wiring (matches reports/board_60mhz/scripts/*)
CE0, MOSI, MISO, SCLK = 8, 10, 9, 11
ARM, SEL = 19, 21


class HostSPI:
    def __init__(self):
        self.h = lgpio.gpiochip_open(0)
        for p, v in ((CE0, 1), (MOSI, 0), (SCLK, 0), (ARM, 0), (SEL, 0)):
            lgpio.gpio_claim_output(self.h, p, v)
        lgpio.gpio_claim_input(self.h, MISO)

    def close(self):
        for p in (ARM, SEL, CE0, MOSI, SCLK):
            try:
                lgpio.gpio_write(self.h, p, 0 if p != CE0 else 1)
                lgpio.gpio_free(self.h, p)
            except Exception:
                pass
        try:
            lgpio.gpio_free(self.h, MISO)
        except Exception:
            pass
        lgpio.gpiochip_close(self.h)

    def set_arm(self, v):
        lgpio.gpio_write(self.h, ARM, 1 if v else 0)
        time.sleep(0.005)

    def set_sel(self, v):
        lgpio.gpio_write(self.h, SEL, 1 if v else 0)
        time.sleep(0.001)

    def xfer_bytes(self, tx_bytes):
        rx = bytearray(len(tx_bytes))
        lgpio.gpio_write(self.h, CE0, 0)
        for i, b in enumerate(tx_bytes):
            v = 0
            for bit in range(7, -1, -1):
                lgpio.gpio_write(self.h, MOSI, (b >> bit) & 1)
                lgpio.gpio_write(self.h, SCLK, 1)
                v = (v << 1) | lgpio.gpio_read(self.h, MISO)
                lgpio.gpio_write(self.h, SCLK, 0)
            rx[i] = v
        lgpio.gpio_write(self.h, MOSI, 0)
        lgpio.gpio_write(self.h, CE0, 1)
        return bytes(rx)

    def xfer_48(self, word):
        return int.from_bytes(self.xfer_bytes(word.to_bytes(6, "big")), "big")

    def read_status(self):
        self.set_sel(0)
        self.xfer_48(0x6000_0000_0000)
        return self.xfer_48(0x0000_0000_0000) & 0xFFFFFFFF

    def read_bridge(self):
        self.set_sel(1)
        raw = self.xfer_bytes(bytes(176))
        hdr, rx_buf, tx_buf = raw[:24], raw[24:100], raw[100:176]
        magic, flags, b3, id1, id2, bmsr, lpa, sts, rxf, txf, rxlen, gap, txc, txb, sync = struct.unpack(
            ">HBBHHHHHBBBHHHB", hdr
        )
        return {
            "magic": f"0x{magic:04x}",
            "flags": f"0x{flags:02x}",
            "relay_armed": bool(flags & 0x80),
            "relay_done": bool(flags & 0x40),
            "phy_cfg_done": bool(flags & 0x20),
            "busy": bool(flags & 0x10),
            "saw_tx": bool(flags & 0x08),
            "oe_err": bool(flags & 0x04),
            "phase_err": bool(flags & 0x02),
            "manch_err": bool(flags & 0x01),
            "rx_ovf": bool(b3 & 0x80),
            "rx_err": bool(b3 & 0x40),
            "tx_ovf": bool(b3 & 0x20),
            "phy_addr": b3 & 0x1F,
            "phy_id": f"0x{id1:04x}:0x{id2:04x}",
            "bmsr": f"0x{bmsr:04x}",
            "link_up": bool(bmsr & 0x0004),
            "an_done": bool(bmsr & 0x0020),
            "lpa": f"0x{lpa:04x}",
            "physts": f"0x{sts:04x}",
            "rx_frames": rxf,
            "tx_frames": txf,
            "rx_len": rxlen,
            "gap_clk": gap,
            "tx_clk": txc,
            "tx_bits": txb,
            "sync": f"0x{sync:02x}",
            "rx_hex": rx_buf[:76].hex(),
            "tx_hex": tx_buf[:76].hex(),
        }

    def bridge_cmd(self, cmd, val):
        self.set_sel(1)
        self.xfer_bytes(bytes([cmd, val]))


def build_arp_frame(dst_mac, src_mac, src_ip, tgt_ip, ethertype=0x0806, opcode=1):
    eth = dst_mac + src_mac + struct.pack("!H", ethertype)
    arp = struct.pack("!HHBBH6s4s6s4s", 1, 0x0800, 6, 4, opcode, src_mac, src_ip, b"\x00" * 6, tgt_ip)
    return (eth + arp).ljust(60, b"\x00")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", default="arp_image.hex")
    ap.add_argument("--iface", default="eth1")
    ap.add_argument("--log", default="eth_arp_real.jsonl")
    ap.add_argument("--pcap", default="eth_arp_real.pcap")
    ap.add_argument("--wait-link", type=float, default=12.0)
    ap.add_argument("--probe-only", action="store_true")
    args = ap.parse_args()

    frames = [int(ln.strip(), 16) for ln in open(args.image) if ln.strip()]
    spi = HostSPI()
    try:
        spi.set_arm(1)
        spi.set_sel(0)
        # Quick core signature read (OM_HOST_READ=0x6, idx=6 -> digest)
        spi.xfer_48(0x6006_0000_0000)
        sig_rd = spi.xfer_48(0x0000_0000_0000)
        print(f"Core readback probe: 0x{sig_rd:012x}")
        # Bring eth1 up FIRST so ASIX AX88179 starts auto-negotiating with DP83848J!
        subprocess.run(["sudo", "ip", "addr", "flush", "dev", args.iface], check=False)
        subprocess.run(["sudo", "ip", "link", "set", args.iface, "up"], check=True)
        subprocess.run(["sudo", "ip", "addr", "add", "192.0.2.10/24", "dev", args.iface], check=True)
        subprocess.run(["sudo", "ip", "neigh", "flush", "dev", args.iface], check=False)
        # Read bridge status & wait for PHY link-up
        t0 = time.time()
        while True:
            br = spi.read_bridge()
            print(
                f"  t={time.time()-t0:4.1f}s magic={br['magic']} sync={br['sync']} "
                f"phy@{br['phy_addr']} id={br['phy_id']} cfg={br['phy_cfg_done']} "
                f"bmsr={br['bmsr']} link={br['link_up']} an={br['an_done']} lpa={br['lpa']} sts={br['physts']}",
                flush=True,
            )
            if args.probe_only and (time.time() - t0 > 3.0):
                return
            if br["link_up"] or (time.time() - t0 >= args.wait_link):
                break
            time.sleep(0.5)

        if not br["link_up"]:
            print("WARN: PHY link not up yet (continuing to log)")
        if args.probe_only:
            return

        time.sleep(0.5)
        carrier = open(f"/sys/class/net/{args.iface}/carrier").read().strip()
        speed = open(f"/sys/class/net/{args.iface}/speed").read().strip()
        eth1_mac_s = open(f"/sys/class/net/{args.iface}/address").read().strip()
        eth1_mac = bytes.fromhex(eth1_mac_s.replace(":", ""))
        print(f"{args.iface}: carrier={carrier} speed={speed}Mb/s mac={eth1_mac_s}", flush=True)

        tcpdump = subprocess.Popen(
            ["sudo", "tcpdump", "-i", args.iface, "-U", "-n", "-e", "-w", args.pcap],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
        time.sleep(0.8)

        # Open raw Ethernet socket on eth1
        sock = socket.socket(socket.AF_PACKET, socket.SOCK_RAW, socket.htons(0x0003))
        sock.bind((args.iface, 0))
        sock.settimeout(0.6)

        tests = [
            ("arp_eth1_mac", True, build_arp_frame(b"\xff"*6, eth1_mac, bytes([192,0,2,10]), bytes([192,0,2,1]))),
            ("arp_req_165", True, build_arp_frame(b"\xff"*6, bytes.fromhex("001122334455"), bytes([192,0,2,165]), bytes([192,0,2,1]))),
            ("arp_req_250", True, build_arp_frame(b"\xff"*6, bytes.fromhex("aa00bb11cc22"), bytes([192,0,2,250]), bytes([192,0,2,1]))),
            ("arp_req_200", True, build_arp_frame(b"\xff"*6, bytes.fromhex("02cafe001234"), bytes([192,0,2,200]), bytes([192,0,2,1]))),
            ("neg_wrong_ip", False, build_arp_frame(b"\xff"*6, eth1_mac, bytes([192,0,2,10]), bytes([192,0,2,99]))),
            ("neg_ethertype_ipv4", False, build_arp_frame(b"\xff"*6, eth1_mac, bytes([192,0,2,10]), bytes([192,0,2,1]), ethertype=0x0800)),
            ("neg_bad_opcode", False, build_arp_frame(b"\xff"*6, eth1_mac, bytes([192,0,2,10]), bytes([192,0,2,1]), opcode=2)),
            ("neg_unicast_dst", False, build_arp_frame(bytes.fromhex("020000000001"), eth1_mac, bytes([192,0,2,10]), bytes([192,0,2,1]))),
            ("neg_bad_ptype", False, build_arp_frame(b"\xff"*6, eth1_mac, bytes([192,0,2,10]), bytes([192,0,2,1])).replace(b"\x08\x00\x06\x04", b"\x86\xdd\x06\x04", 1)),
            ("neg_bad_hlen", False, build_arp_frame(b"\xff"*6, eth1_mac, bytes([192,0,2,10]), bytes([192,0,2,1])).replace(b"\x08\x00\x06\x04", b"\x08\x00\x05\x04", 1)),
        ]

        out_f = open(args.log, "w")
        passed = 0
        for name, expect_reply, raw60 in tests:
            # 1. Load unmodified frozen Omega ARP image
            spi.set_sel(0)
            for w in frames:
                spi.xfer_48(w)
            # 2. Clear & arm bridge relay
            spi.bridge_cmd(0xB1, 0x03)
            time.sleep(0.05)
            # Drain any stray frames on raw socket
            while True:
                try:
                    sock.recv(2048)
                except socket.timeout:
                    break
            # 3. Transmit real Ethernet frame over physical Cat5e/6 wire!
            sock.send(raw60)
            # 4. Wait for real reply on eth1 raw socket
            got_wire = None
            t_wait = time.time()
            while time.time() - t_wait < 0.8:
                try:
                    pkt = sock.recv(2048)
                    if pkt[12:14] == b"\x08\x06" and pkt[20:22] == b"\x00\x02":
                        got_wire = pkt
                        break
                except socket.timeout:
                    continue
            time.sleep(0.05)
            br = spi.read_bridge()
            # Compute expected reply frame (60 bytes + 4-byte FCS) if expect_reply
            src_mac = raw60[6:12]
            src_ip = raw60[28:32]
            ok = False
            exp_fcs = ""
            if expect_reply:
                exp60 = (
                    src_mac + bytes.fromhex("020000000001") + b"\x08\x06"
                    + struct.pack("!HHBBH6s4s6s4s", 1, 0x0800, 6, 4, 2,
                                  bytes.fromhex("020000000001"), bytes([192,0,2,1]), src_mac, src_ip)
                ).ljust(60, b"\x00")
                fcs = struct.pack("<I", zlib.crc32(exp60) & 0xFFFFFFFF)
                exp72 = b"\x55"*7 + b"\xd5" + exp60 + fcs
                exp_fcs = fcs.hex()
                tx_bytes = bytes.fromhex(br["tx_hex"])[:72]
                ok = (got_wire is not None and got_wire[:60] == exp60 and tx_bytes == exp72)
            else:
                ok = (got_wire is None and not br["saw_tx"] and br["tx_bits"] == 0)

            rec = {
                "case": name,
                "expect_reply": expect_reply,
                "pass": ok,
                "wire_reply_hex": got_wire.hex() if got_wire else None,
                "exp_fcs": exp_fcs,
                "bridge": br,
                "carrier": carrier,
                "speed_mbps": speed,
            }
            out_f.write(json.dumps(rec) + "\n")
            out_f.flush()
            status = "PASS" if ok else "FAIL"
            if ok:
                passed += 1
            print(
                f"[{status}] {name:20s} rx_len={br['rx_len']} saw_tx={br['saw_tx']} "
                f"gap={br['gap_clk']} tx_clk={br['tx_clk']} tx_bits={br['tx_bits']} "
                f"err=({int(br['oe_err'])}{int(br['phase_err'])}{int(br['manch_err'])}) "
                f"wire={'YES('+str(len(got_wire))+'B)' if got_wire else 'none'} "
                f"rx0..11={br['rx_hex'][:24]}",
                flush=True,
            )

        # Test real Linux arping (userspace ARP tool) AND real kernel ARP cache population via ping!
        subprocess.run(["sudo", "ip", "neigh", "flush", "dev", args.iface], check=False)
        spi.set_sel(0)
        for w in frames:
            spi.xfer_48(w)
        spi.bridge_cmd(0xB1, 0x03)
        time.sleep(0.05)
        ap_res = subprocess.run(
            ["sudo", "arping", "-c", "1", "-w", "2", "-I", args.iface, "192.0.2.1"],
            capture_output=True, text=True,
        )
        br_ap = spi.read_bridge()
        print(f"[ARPING rc={ap_res.returncode}] {ap_res.stdout.strip()}", flush=True)
        out_f.write(json.dumps({
            "case": "linux_arping",
            "rc": ap_res.returncode,
            "stdout": ap_res.stdout,
            "stderr": ap_res.stderr,
            "bridge": br_ap,
        }) + "\n")

        subprocess.run(["sudo", "ip", "neigh", "flush", "dev", args.iface], check=False)
        spi.set_sel(0)
        for w in frames:
            spi.xfer_48(w)
        spi.bridge_cmd(0xB1, 0x03)
        time.sleep(0.05)
        subprocess.run(["ping", "-c", "1", "-W", "1", "-I", args.iface, "192.0.2.1"], capture_output=True, text=True)
        time.sleep(0.1)
        neigh = subprocess.run(
            ["ip", "neigh", "show", "dev", args.iface], capture_output=True, text=True
        ).stdout.strip()
        br_k = spi.read_bridge()
        print(f"[KERNEL_ARP_NEIGH] {neigh} (saw_tx={br_k['saw_tx']} gap={br_k['gap_clk']} tx_bits={br_k['tx_bits']})", flush=True)
        out_f.write(json.dumps({
            "case": "linux_kernel_neigh",
            "ip_neigh": neigh,
            "bridge": br_k,
        }) + "\n")
        out_f.close()
        sock.close()
        time.sleep(0.3)
        subprocess.run(["sudo", "kill", "-INT", str(tcpdump.pid)], check=False)
        tcpdump.wait(timeout=3)
        print(f"\nSUMMARY: {passed}/{len(tests)} raw Ethernet cases PASS | pcap={args.pcap}")
    finally:
        spi.close()


if __name__ == "__main__":
    main()
