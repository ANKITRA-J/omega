"""Run USB Low-Speed interrupt IN (36 MHz, 1.5 Mb/s) via on-FPGA peer live on pi3."""
import json, sys, time
from pathlib import Path

CS, MOSI, MISO, SCLK, ARM, SEL = 8, 10, 9, 11, 19, 21

def usb_crc(bits, width, poly):
    mask = (1 << width) - 1
    crc = mask
    for b in bits:
        top = (crc >> (width - 1)) ^ int(b)
        crc = ((crc << 1) & mask) ^ (poly if top else 0)
    return crc

def usb_decode(cells):
    assert len(cells) >= 11, f"too short: {len(cells)}"
    assert cells[:8] == [2, 1, 2, 1, 2, 1, 2, 2], f"bad sync: {cells[:8]}"
    assert cells[-3:] == [0, 0, 1], f"bad EOP: {cells[-3:]}"
    prev, ones, raw = 2, 1, ""
    for line in cells[8:-3]:
        assert line in (1, 2), f"bad line {line}"
        b = int(line == prev)
        if ones == 6:
            assert b == 0, "stuff violation"
        else:
            raw += str(b)
        ones = ones + 1 if b else 0
        prev = line
    assert ones != 6 and len(raw) % 8 == 0, f"bad raw len {len(raw)}"
    pkt = bytes(int(raw[i:i+8][::-1], 2) for i in range(0, len(raw), 8))
    pid = pkt[0]
    assert (pid >> 4) ^ (pid & 15) == 15, f"bad pid {pid:02x}"
    if pid == 0x5a:
        assert len(pkt) == 1
        return pid, None
    assert len(pkt) >= 3 and usb_crc(raw[8:], 16, 0x8005) == 0x800d, f"bad crc16 {pkt.hex()}"
    return pid, pkt[1:-2]

def main():
    import lgpio
    bundle = json.loads(Path("usb_cases_60.json").read_text())
    out_path = Path("pi3-usb-60mhz.jsonl")
    chip = lgpio.gpiochip_open(0)
    passed = total = 0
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
            for i in range(255, -1, -1):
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
            for _ in range(336):
                lgpio.gpio_write(chip, SCLK, 1)
                val = (val << 1) | lgpio.gpio_read(chip, MISO)
                lgpio.gpio_write(chip, SCLK, 0)
            lgpio.gpio_write(chip, CS, 1)
            lgpio.gpio_write(chip, SEL, 0)
            return dict(
                magic=f"{(val >> 320) & 0xffff:04x}",
                flags=(val >> 312) & 0xff,
                turnaround_clk=(val >> 296) & 0xffff,
                active_clk=(val >> 280) & 0xffff,
                cap_cells=(val >> 272) & 0xff,
                glitch_cnt=(val >> 264) & 0xff,
                align_err=(val >> 256) & 0xff,
                seq=(val >> 248) & 0xff,
                raw_cells_hex=f"{val & ((1<<240)-1):060x}",
                raw_int=val & ((1<<240)-1),
            )

        with out_path.open("w") as log:
            for img_case in bundle:
                lgpio.gpio_write(chip, ARM, 0)
                lgpio.gpio_write(chip, SEL, 0)
                lgpio.gpio_write(chip, CS, 1)
                time.sleep(0.002)
                lgpio.gpio_write(chip, ARM, 1)
                time.sleep(0.002)
                for h in img_case["frames"]:
                    send48(int(h, 16))
                time.sleep(0.005)
                for tx in img_case["txns"]:
                    total += 1
                    send_cmd(tx["cmd_hex"])
                    time.sleep(0.003)
                    cap = read_cap()
                    raw_i = cap.pop("raw_int")
                    n = cap["cap_cells"]
                    cells = [(raw_i >> (2 * (n - 1 - i))) & 3 for i in range(n)]
                    busy = bool(cap["flags"] & 0x80)
                    saw_resp = bool(cap["flags"] & 0x40)
                    ovf = bool(cap["flags"] & 0x20)
                    oe_err = bool(cap["flags"] & 0x10)
                    err = None
                    decoded = None
                    if tx["expect_pid"] is None:
                        ok = (cap["magic"] == "5542" and not busy and not saw_resp and n == 0 and not ovf and not oe_err)
                    else:
                        try:
                            pid, data = usb_decode(cells)
                            decoded = dict(pid=f"0x{pid:02x}", data_hex=None if data is None else data.hex())
                            exp_data = None if tx["expect_data_hex"] is None else tx["expect_data_hex"]
                            ok = (cap["magic"] == "5542" and not busy and saw_resp and not ovf and not oe_err
                                  and cap["glitch_cnt"] == 0 and cap["align_err"] == 0
                                  and cap["active_clk"] == n * 40
                                  and 80 <= cap["turnaround_clk"] <= 260
                                  and pid == tx["expect_pid"]
                                  and decoded["data_hex"] == exp_data)
                        except AssertionError as e:
                            err = str(e)
                            ok = False
                    if ok:
                        passed += 1
                    row = dict(image=img_case["name"], addr=img_case["addr"], ep=img_case["ep"],
                               txn=tx["name"], ok=ok, decoded=decoded, error=err, capture=cap)
                    log.write(json.dumps(row) + "\n")
                    print(f"{'PASS' if ok else 'FAIL'} {img_case['name']:10s} {tx['name']:14s} "
                          f"flags=0x{cap['flags']:02x} turn={cap['turnaround_clk']:3d} "
                          f"cells={n:3d} gl={cap['glitch_cnt']} al={cap['align_err']} "
                          f"dec={decoded} {err or ''}", flush=True)
                lgpio.gpio_write(chip, ARM, 0)
    finally:
        lgpio.gpio_write(chip, ARM, 0)
        lgpio.gpio_write(chip, SEL, 0)
        lgpio.gpiochip_close(chip)
    print(f"SUMMARY {passed}/{total} PASS")
    sys.exit(0 if passed == total else 1)

if __name__ == "__main__":
    main()
