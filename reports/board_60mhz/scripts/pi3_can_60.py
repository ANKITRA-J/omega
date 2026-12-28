"""Run CAN 2.0A RX+ACK Mode 1 (JA3 -> BCM9 -> JB3) live on pi3."""
import json, time, hashlib, sys
from pathlib import Path

CS, MOSI, MISO, SCLK, ARM, SEL = 8, 10, 9, 11, 19, 21

def parse_record(val):
    return dict(
        magic=f"{(val >> 792) & 0xffff:04x}",
        version=(val >> 784) & 0xff,
        flags=(val >> 776) & 0xff,
        cells=(val >> 768) & 0xff,
        strobes=(val >> 760) & 0xff,
        phase=(val >> 752) & 0xff,
        first=(val >> 728) & 0xffff,
        width=(val >> 712) & 0xffff,
        last=(val >> 711 - 15) & 0xffff,
        cycles=(val >> 680) & 0xffff,
        sent=f"{(val >> 536) & ((1<<144)-1):036x}",
        returned_a=f"{(val >> 392) & ((1<<144)-1):036x}",
        returned_b=f"{(val >> 248) & ((1<<144)-1):036x}",
        ack=f"{(val >> 104) & ((1<<144)-1):036x}",
        decoded=f"{val & ((1<<104)-1):026x}",
    )

def main():
    import lgpio
    cases = json.loads(Path("can_cases_60.json").read_text())
    out_path = Path("pi3-can-60mhz.jsonl")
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

        def read_cap():
            lgpio.gpio_write(chip, SEL, 1)
            lgpio.gpio_write(chip, CS, 0)
            val = 0
            for _ in range(808):
                lgpio.gpio_write(chip, SCLK, 1)
                val = (val << 1) | lgpio.gpio_read(chip, MISO)
                lgpio.gpio_write(chip, SCLK, 0)
            lgpio.gpio_write(chip, CS, 1)
            lgpio.gpio_write(chip, SEL, 0)
            return val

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
                # Wait up to 80 ms for host delay (16.7 ms) + frame (~0.25 ms) + margin
                time.sleep(0.08)
                raw_cap = read_cap()
                rec = parse_record(raw_cap)
                lgpio.gpio_write(chip, ARM, 0)

                sent_i = int(rec["sent"], 16)
                reta_i = int(rec["returned_a"], 16)
                retb_i = int(rec["returned_b"], 16)
                ack_i = int(rec["ack"], 16)
                exp_seq_i = int(c["seq"], 2)
                wire_ok = (sent_i == exp_seq_i)
                loopback_ok = (reta_i == (sent_i & ~ack_i)) and (retb_i == reta_i)
                flags_ok = ((rec["flags"] & 0x3f) == 0x01)
                ack_ok = (rec["width"] == 120 and ack_i != 0 and (ack_i & (ack_i - 1)) == 0) if c["expected_ack"] else (rec["width"] == 0 and ack_i == 0)
                # Note: decoded has raw bits when valid (for bad_stuff/fmt/dlc, decoded stops early)
                dec_bits = bin(int(rec["decoded"], 16))[2:].zfill(rec["strobes"])
                dec_ok = (dec_bits == c["raw"]) if c["expected_ack"] else True
                ok = (rec["magic"] == "ca50" and wire_ok and loopback_ok and flags_ok and ack_ok and dec_ok)
                if ok:
                    passed += 1
                row = dict(
                    name=c["name"],
                    id=f"0x{c['id']:03x}",
                    dlc=c["dlc"],
                    expected_ack=c["expected_ack"],
                    ok=ok,
                    checks=dict(wire=wire_ok, loopback=loopback_ok, flags=flags_ok, ack=ack_ok, dec=dec_ok),
                    record=rec,
                )
                log.write(json.dumps(row) + "\n")
                print(f"{'PASS' if ok else 'FAIL'} {c['name']:18s} magic={rec['magic']} flags=0x{rec['flags']:02x} "
                      f"cells={rec['cells']:3d} strobes={rec['strobes']:2d} width={rec['width']:2d} "
                      f"wire={int(wire_ok)} loop={int(loopback_ok)} ack={int(ack_ok)} dec={int(dec_ok)}", flush=True)
    finally:
        lgpio.gpio_write(chip, ARM, 0)
        lgpio.gpio_write(chip, SEL, 0)
        lgpio.gpiochip_close(chip)
    print(f"SUMMARY {passed}/{len(cases)} PASS")
    sys.exit(0 if passed == len(cases) else 1)

if __name__ == "__main__":
    main()
