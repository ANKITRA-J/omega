"""Run 60.0 MHz UART->SPI burst + fault injection + 1.25 Mbaud cliff on pi3."""
import json, sys, time, zlib
from datetime import datetime, timezone
from pathlib import Path

def rev(v, n):
    return int(f"{v:0{n}b}"[::-1], 2)

def checksum(data):
    return rev(zlib.crc32(bytes(rev(b, 8) for b in data)) ^ 0xffffffff, 32)

def expected(data, inject):
    obs = bytearray(data)
    if inject:
        obs[2] ^= 0x10
    return checksum(data), checksum(obs)

def main():
    import lgpio, serial
    CS, MOSI, MISO, SCLK, ARM, FAULT = 8, 10, 9, 11, 19, 21
    words = [int(h, 16) for h in json.loads(Path("link60_frames.json").read_text())]
    out_log = Path("pi3-link-60mhz.jsonl")

    def frame_cmd(cmd, lane=0, addr=0, data=0):
        c = {"nop": 0, "abort": 5, "read": 6}[cmd]
        return (c << 44) | (lane << 42) | (addr << 32) | data

    h = lgpio.gpiochip_open(0)
    passed = total = 0
    try:
        for p, v in [(ARM, 0), (FAULT, 0), (CS, 1), (SCLK, 0), (MOSI, 0)]:
            lgpio.gpio_claim_output(h, p, v)
        lgpio.gpio_claim_input(h, MISO)
        gw, gr = lgpio.gpio_write, lgpio.gpio_read

        def send(w):
            rx = 0
            gw(h, CS, 0)
            for i in range(47, -1, -1):
                gw(h, MOSI, (w >> i) & 1)
                gw(h, SCLK, 1)
                rx = (rx << 1) | gr(h, MISO)
                gw(h, SCLK, 0)
            gw(h, CS, 1)
            if (rx >> 32) != 0x4f4d:
                raise RuntimeError(f"Bad SPI sig {rx:012x}")
            return rx & 0xffffffff

        def read_reg(lane, idx):
            send(frame_cmd("read", lane, idx))
            return send(frame_cmd("nop"))

        def run_one(baud, data, inject):
            gw(h, ARM, 0)
            gw(h, FAULT, 1 if inject else 0)
            with serial.Serial("/dev/ttyUSB1", baud, timeout=1, write_timeout=1) as uart:
                time.sleep(0.002)
                gw(h, ARM, 1)
                time.sleep(0.002)
                for w in words:
                    send(w)
                if uart.write(bytes([0x55, 0x55]) + data) != 10:
                    raise RuntimeError("Short UART write")
                uart.flush()
                time.sleep(0.020)
                st = read_reg(0, 0)
                e2 = read_reg(2, 7)
                e3 = read_reg(3, 7)
            gw(h, ARM, 0)
            return st, e2, e3

        default_data = bytes.fromhex("00ff55aa8101fd73")
        sweep_bauds = [
            57600, 115200, 230400, 460800, 921600,
            1000000, 1100000, 1152000, 1200000, 1225000, 1240000, 1250000,
            1260000, 1275000, 1300000, 1500000, 2000000
        ]
        patterns = [
            bytes.fromhex("0000000000000000"),
            bytes.fromhex("ffffffffffffffff"),
            bytes.fromhex("55aa55aa55aa55aa"),
            bytes.fromhex("aa55aa55aa55aa55"),
            bytes.fromhex("00ff55aa8101fd73"),
            bytes.fromhex("0102040810204080"),
        ]
        with out_log.open("w") as lf:
            # 1) Full baud sweep up to 2.0 Mbaud (expected ceiling: 60 MHz / 48 = 1,250,000 baud!)
            for baud in sweep_bauds:
                total += 1
                st, e2, e3 = run_one(baud, default_data, False)
                exp2, exp3 = expected(default_data, False)
                is_pass = ((st & 0xffffff7f) == 0x10 and (e2, e3) == (exp2, exp3))
                is_reject = (st == 0x9bbd0050)
                ok = is_pass if baud <= 1250000 else (is_pass or is_reject)
                if ok:
                    passed += 1
                verdict = "PASS" if is_pass else ("REJECT" if is_reject else "OTHER")
                lf.write(json.dumps(dict(kind="sweep", baud=baud, inject=False, data=default_data.hex(),
                                         status=f"0x{st:08x}", e2=f"0x{e2:08x}", e3=f"0x{e3:08x}",
                                         verdict=verdict, ok=ok)) + "\n")
                print(f"{verdict:6s} sweep   baud={baud:7d} ({60e6/baud:5.2f} clk/bit) st=0x{st:08x} e2=0x{e2:08x} e3=0x{e3:08x}", flush=True)
            # 2) Fault injection + recovery + boundary patterns at 1.0 Mbaud (cleanly inside 1.25 Mbaud!)
            for idx, pat in enumerate(patterns):
                for inject in (False, True):
                    total += 1
                    st, e2, e3 = run_one(1000000, pat, inject)
                    exp2, exp3 = expected(pat, inject)
                    ok = ((st & 0xffffff7f) == 0x10 and (e2, e3) == (exp2, exp3))
                    if ok:
                        passed += 1
                    lf.write(json.dumps(dict(kind="pattern_1m", idx=idx, baud=1000000, inject=inject,
                                             data=pat.hex(), status=f"0x{st:08x}",
                                             e2=f"0x{e2:08x}", e3=f"0x{e3:08x}", ok=ok)) + "\n")
                    print(f"{'PASS' if ok else 'FAIL':6s} pat{idx}    baud=1000000 inj={int(inject)} st=0x{st:08x} e2=0x{e2:08x} e3=0x{e3:08x}", flush=True)
            # 3) Recovery at 115200 after 2.0 Mbaud & fault injection
            total += 1
            st, e2, e3 = run_one(115200, default_data, False)
            exp2, exp3 = expected(default_data, False)
            ok = ((st & 0xffffff7f) == 0x10 and (e2, e3) == (exp2, exp3))
            if ok:
                passed += 1
            lf.write(json.dumps(dict(kind="recovery", baud=115200, inject=False, data=default_data.hex(),
                                     status=f"0x{st:08x}", e2=f"0x{e2:08x}", e3=f"0x{e3:08x}", ok=ok)) + "\n")
            print(f"{'PASS' if ok else 'FAIL':6s} recov   baud= 115200 st=0x{st:08x} e2=0x{e2:08x} e3=0x{e3:08x}", flush=True)
    finally:
        for p in (ARM, FAULT, MOSI, SCLK, CS):
            try: gw(h, p, 0)
            except Exception: pass
        lgpio.gpiochip_close(h)
    print(f"SUMMARY {passed}/{total} OK")
    sys.exit(0 if passed == total else 1)

if __name__ == "__main__":
    main()
