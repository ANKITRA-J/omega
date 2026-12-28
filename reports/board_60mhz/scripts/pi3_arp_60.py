"""Run Ethernet ARP (36 MHz scaled = 6.0 Mb/s) via on-FPGA peer live on pi3."""
import json, sys, time
from pathlib import Path
from zlib import crc32

CS, MOSI, MISO, SCLK, ARM, SEL = 8, 10, 9, 11, 19, 21
PREAMBLE = b"\x55" * 7 + b"\xd5"

def unpack_reply(val):
    # Each bit was shifted in order (byte 0 bit 0 first -> MSB at bit 575).
    out = bytearray(72)
    for bi in range(72):
        b = 0
        for bit in range(8):
            idx = bi * 8 + bit
            if (val >> (575 - idx)) & 1:
                b |= 1 << bit
        out[bi] = b
    return bytes(out)

def main():
    import lgpio
    cases = json.loads(Path("arp_cases.json").read_text())
    out_path = Path("pi3-arp-60mhz-10mbps.jsonl")
    chip = lgpio.gpiochip_open(0)
    passed = 0
    try:
        lgpio.gpio_claim_output(chip, ARM, 0)
        lgpio.gpio_claim_output(chip, SEL, 0)
        lgpio.gpio_claim_output(chip, CS, 1)
        lgpio.gpio_claim_output(chip, SCLK, 0)
        lgpio.gpio_claim_output(chip, MOSI, 0)
        lgpio.gpio_claim_input(chip, MISO)

        def send48(word):
            rx = 0
            lgpio.gpio_write(chip, CS, 0)
            for i in range(47, -1, -1):
                lgpio.gpio_write(chip, MOSI, (word >> i) & 1)
                lgpio.gpio_write(chip, SCLK, 1)
                rx = (rx << 1) | lgpio.gpio_read(chip, MISO)
                lgpio.gpio_write(chip, SCLK, 0)
            lgpio.gpio_write(chip, CS, 1)
            if (rx >> 32) != 0x4f4d:
                raise RuntimeError(f"Bad SPI sig {rx:012x}")
            return rx & 0xffffffff

        def send_cmd(cmd_hex):
            val = int(cmd_hex, 16)
            lgpio.gpio_write(chip, SEL, 1)
            lgpio.gpio_write(chip, CS, 0)
            for i in range(607, -1, -1):
                lgpio.gpio_write(chip, MOSI, (val >> i) & 1)
                lgpio.gpio_write(chip, SCLK, 1)
                lgpio.gpio_write(chip, SCLK, 0)
            lgpio.gpio_write(chip, CS, 1)
            lgpio.gpio_write(chip, SEL, 0)

        def read_cap():
            lgpio.gpio_write(chip, SEL, 1)
            lgpio.gpio_write(chip, MOSI, 0)
            lgpio.gpio_write(chip, CS, 0)
            val = 0
            for _ in range(672):
                lgpio.gpio_write(chip, SCLK, 1)
                val = (val << 1) | lgpio.gpio_read(chip, MISO)
                lgpio.gpio_write(chip, SCLK, 0)
            lgpio.gpio_write(chip, CS, 1)
            lgpio.gpio_write(chip, SEL, 0)
            return dict(
                magic=f"{(val >> 656) & 0xffff:04x}",
                flags=(val >> 648) & 0xff,
                gap_clk=(val >> 632) & 0xffff,
                tx_clk=(val >> 616) & 0xffff,
                tx_bits=(val >> 600) & 0xffff,
                seq=(val >> 592) & 0xff,
                pads=(val >> 584) & 0xff,
                reply_bytes=unpack_reply(val & ((1<<576)-1)),
            )

        with out_path.open("w") as log:
            for c in cases:
                lgpio.gpio_write(chip, ARM, 0)
                lgpio.gpio_write(chip, SEL, 0)
                lgpio.gpio_write(chip, CS, 1)
                time.sleep(0.002)
                lgpio.gpio_write(chip, ARM, 1)
                time.sleep(0.002)
                for h in c["frames"]:
                    send48(int(h, 16))
                time.sleep(0.003)
                send_cmd(c["cmd_hex"])
                time.sleep(0.005)
                cap = read_cap()
                reply = cap.pop("reply_bytes")
                lgpio.gpio_write(chip, ARM, 0)
                busy = bool(cap["flags"] & 0x80)
                saw_tx = bool(cap["flags"] & 0x40)
                tx_ovf = bool(cap["flags"] & 0x20)
                oe_err = bool(cap["flags"] & 0x10)
                phase_err = bool(cap["flags"] & 0x08)
                manch_err = bool(cap["flags"] & 0x04)
                fcs_ok = False
                if c["expect_reply_hex"] is None:
                    ok = (cap["magic"] == "4152" and not busy and not saw_tx and cap["tx_bits"] == 0 and not tx_ovf and not oe_err)
                else:
                    fcs_ok = (int.from_bytes(reply[-4:], "little") == crc32(reply[8:-4]))
                    ok = (cap["magic"] == "4152" and not busy and saw_tx and not tx_ovf and not oe_err
                          and not phase_err and not manch_err
                          and cap["tx_clk"] == 3456 and cap["tx_bits"] == 576
                          and cap["gap_clk"] >= 96 * 6
                          and reply[:8] == PREAMBLE and fcs_ok
                          and reply.hex() == c["expect_reply_hex"])
                if ok:
                    passed += 1
                row = dict(name=c["name"], local_mac=c["local_mac"], local_ip=c["local_ip"],
                           stretch=c["stretch"], req_hex=c["req_hex"],
                           reply_hex=reply.hex() if saw_tx else None,
                           fcs_ok=fcs_ok if saw_tx else None, ok=ok, capture=cap)
                log.write(json.dumps(row) + "\n")
                print(f"{'PASS' if ok else 'FAIL'} {c['name']:22s} flags=0x{cap['flags']:02x} "
                      f"gap={cap['gap_clk']:4d} txclk={cap['tx_clk']:4d} bits={cap['tx_bits']:3d} "
                      f"fcs={fcs_ok}", flush=True)
    finally:
        lgpio.gpio_write(chip, ARM, 0)
        lgpio.gpio_write(chip, SEL, 0)
        lgpio.gpiochip_close(chip)
    print(f"SUMMARY {passed}/{len(cases)} PASS")
    sys.exit(0 if passed == len(cases) else 1)

if __name__ == "__main__":
    main()
