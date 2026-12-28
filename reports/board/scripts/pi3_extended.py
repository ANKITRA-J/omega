import hashlib
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from random import Random

sys.path.insert(0, str(Path("tools").resolve()))
import lgpio
import serial
import arty_link

words = arty_link.frames()
out_dir = Path("build/board")
out_dir.mkdir(parents=True, exist_ok=True)
out_log = out_dir / "pi3-extended.jsonl"
bit_sha = hashlib.sha256(
    Path("build/arty_link/omega-arty-link.bit").read_bytes()
).hexdigest() if Path("build/arty_link/omega-arty-link.bit").exists() else "already_flashed_fd00d3d011474d60d0ba2241a882c70bc431789b51f86dfe17a31de60e14537c"

# BCM pins matching Digilent Pmod HAT on pi3
CS, MOSI, MISO, SCLK, ARM, FAULT = 8, 10, 9, 11, 19, 21


def emit(lf, ev, **kw):
    row = {
        "event": ev,
        "utc": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
        **kw,
    }
    lf.write(json.dumps(row) + "\n")
    return row


h = lgpio.gpiochip_open(0)
try:
    for p, v in [(ARM, 0), (FAULT, 0), (CS, 1), (SCLK, 0), (MOSI, 0)]:
        lgpio.gpio_claim_output(h, p, v)
    lgpio.gpio_claim_input(h, MISO)

    gw = lgpio.gpio_write
    gr = lgpio.gpio_read

    def xfer6(tx_bytes):
        gw(h, CS, 0)
        rx = bytearray(6)
        for bi in range(6):
            b = tx_bytes[bi]
            rb = 0
            for k in range(7, -1, -1):
                gw(h, MOSI, (b >> k) & 1)
                gw(h, SCLK, 1)
                rb = (rb << 1) | gr(h, MISO)
                gw(h, SCLK, 0)
            rx[bi] = rb
        gw(h, CS, 1)
        return bytes(rx)

    def send(word):
        rx = int.from_bytes(xfer6(word.to_bytes(6, "big")), "big")
        if (rx >> 32) != 0x4F4D:
            raise RuntimeError(f"Invalid SPI reply header {rx:012x}")
        return rx & 0xFFFFFFFF

    def read_reg(lane, index):
        send(arty_link.frame("read", lane, index))
        return send(arty_link.frame("nop"))

    uart = serial.Serial("/dev/ttyUSB1", 115200, timeout=1, write_timeout=1)
    try:
        def run_burst(data, inject, baud, wait_s=None):
            gw(h, ARM, 0)
            uart.baudrate = baud
            uart.reset_input_buffer()
            gw(h, FAULT, 1 if inject else 0)
            time.sleep(0.001)
            gw(h, ARM, 1)
            time.sleep(0.001)
            for w in words:
                send(w)
            if uart.write(bytes([0x55, 0x55]) + data) != 10:
                raise RuntimeError("Short USB write")
            uart.flush()
            if wait_s is None:
                wait_s = max(0.025, 130.0 / baud)
            time.sleep(wait_s)
            st, src, ret = read_reg(0, 0), read_reg(2, 7), read_reg(3, 7)
            gw(h, ARM, 0)
            exp_src, exp_ret = arty_link.expected(data, inject)
            ok = (st & 0xFFFFFF7F) == 0x10 and (src, ret) == (exp_src, exp_ret)
            return ok, st, src, ret, exp_src, exp_ret

        with open(out_log, "w") as lf:
            t_start = time.monotonic()
            emit(
                lf,
                "start",
                board="pi3",
                fpga="xc7a35t (idcode 0x362d093)",
                bitstream_sha256=bit_sha,
                transport="lgpio bit-bang SPI mode 0 + /dev/ttyUSB1",
                spi_frames=len(words),
            )

            # 0. Disarm / arm sanity
            gw(h, ARM, 0)
            time.sleep(0.002)
            dis0 = xfer6(arty_link.frame("nop").to_bytes(6, "big")).hex()
            gw(h, ARM, 1)
            time.sleep(0.002)
            arm0 = xfer6(arty_link.frame("nop").to_bytes(6, "big")).hex()
            gw(h, ARM, 0)
            print(f"PROBE disarm={dis0} arm={arm0}", flush=True)
            emit(lf, "probe", disarm=dis0, arm=arm0)
            assert dis0[:4] != "4f4d" and arm0[:4] == "4f4d"

            # 1. Fine cliff sweep around 520,833 baud (25 MHz / 48)
            print("=== FINE CLIFF ===", flush=True)
            cliff_bauds = [480000, 500000, 505000, 510000, 515000, 520000, 525000, 530000, 540000, 550000, 576000]
            pat = bytes.fromhex("0123456789abcdef")
            for b in cliff_bauds:
                ok, st, src, ret, es, er = run_burst(pat, False, b, wait_s=0.04)
                r = emit(lf, "cliff", baud=b, clk_per_bit=round(25e6 / b, 2), ok=ok,
                         status=f"0x{st:08x}", src=f"0x{src:08x}", ret=f"0x{ret:08x}")
                print(f"  baud={b:>6d} ({r['clk_per_bit']:>5.2f} clk/bit) ok={ok} st={r['status']}", flush=True)

            # 2. Recovery right after 921,600 reject (frozen=1 -> disarm -> re-arm -> 115,200)
            print("=== RECOVERY TESTS ===", flush=True)
            ok_bad, st_bad, *_ = run_burst(pat, False, 921600, wait_s=0.03)
            ok_rec1, st_rec1, src_r1, ret_r1, *_ = run_burst(pat, False, 115200, wait_s=0.03)
            emit(lf, "recovery_after_reject", reject_ok=ok_bad, reject_status=f"0x{st_bad:08x}",
                 recovery_ok=ok_rec1, recovery_status=f"0x{st_rec1:08x}")
            print(f"  after 921.6k (st=0x{st_bad:08x}): recovery ok={ok_rec1} st=0x{st_rec1:08x}", flush=True)
            assert (not ok_bad) and st_bad == 0x9BBD0050 and ok_rec1 and st_rec1 == 0x10

            # 3. Recovery right after 4,800 trace wrap (wrapped=1 -> 115,200)
            ok_w, st_w, *_ = run_burst(pat, False, 4800, wait_s=0.06)
            ok_rec2, st_rec2, *_ = run_burst(pat, False, 115200, wait_s=0.03)
            emit(lf, "recovery_after_wrap", wrap_ok=ok_w, wrap_status=f"0x{st_w:08x}",
                 recovery_ok=ok_rec2, recovery_status=f"0x{st_rec2:08x}")
            print(f"  after 4.8k (st=0x{st_w:08x}): recovery ok={ok_rec2} st=0x{st_rec2:08x}", flush=True)
            assert ok_w and st_w == 0x90 and ok_rec2 and st_rec2 == 0x10

            # 4. Corner payloads at 115200, 460800, 500000 (clean + flip19 + recovery)
            print("=== CORNER PAYLOADS ===", flush=True)
            corners = [
                "0000000000000000",
                "ffffffffffffffff",
                "5555555555555555",
                "aaaaaaaaaaaaaaaa",
                "00ff55aa8101fd73",
                "f00f0ff012345678",
                "8000000000000001",
                "0102040810204080",
            ]
            c_pass = 0
            c_total = 0
            for b in (115200, 460800, 500000):
                for hx in corners:
                    d = bytes.fromhex(hx)
                    for mode, inj in [("clean", False), ("flip19", True), ("recovery", False)]:
                        ok, st, src, ret, es, er = run_burst(d, inj, b, wait_s=0.03)
                        c_total += 1
                        if ok:
                            c_pass += 1
                        emit(lf, "corner", baud=b, data=hx, mode=mode, ok=ok,
                             status=f"0x{st:08x}", src=f"0x{src:08x}", ret=f"0x{ret:08x}")
                        if not ok:
                            raise RuntimeError(f"Corner FAIL {b} {hx} {mode} st=0x{st:08x}")
            print(f"  corners: {c_pass}/{c_total} PASS", flush=True)

            # 5. Fast endurance: 350 groups = 1,050 bursts (8,400 payload bytes) across 7 rates
            print("=== ENDURANCE 350G (1,050 BURSTS) ===", flush=True)
            rng = Random(20261228)
            bauds = [9600, 19200, 38400, 57600, 115200, 230400, 460800]
            e_t0 = time.monotonic()
            done = 0
            for g in range(350):
                d = rng.randbytes(8)
                b = bauds[g % len(bauds)]
                for mode, inj in [("clean", False), ("flip19", True), ("recovery", False)]:
                    ok, st, src, ret, es, er = run_burst(d, inj, b)
                    if not ok:
                        emit(lf, "endurance_fail", group=g, baud=b, data=d.hex(), mode=mode,
                             status=f"0x{st:08x}", src=f"0x{src:08x}", ret=f"0x{ret:08x}")
                        raise RuntimeError(f"Endurance FAIL g={g} b={b} mode={mode} st=0x{st:08x}")
                    emit(lf, "endurance_pass", group=g, baud=b, data=d.hex(), mode=mode,
                         status=st, src=src, ret=ret)
                    done += 1
                if (g + 1) % 70 == 0:
                    print(f"  progress: {g+1}/350 groups ({done} bursts, {time.monotonic()-e_t0:.1f}s)", flush=True)

            # 6. Final disarm probe
            gw(h, ARM, 0)
            time.sleep(0.002)
            dis_end = xfer6(arty_link.frame("nop").to_bytes(6, "big")).hex()
            emit(
                lf,
                "complete",
                corner_bursts=c_pass,
                endurance_bursts=done,
                endurance_bytes=8 * done,
                endurance_seconds=round(time.monotonic() - e_t0, 3),
                total_seconds=round(time.monotonic() - t_start, 3),
                final_disarm=dis_end,
            )
            print(f"COMPLETE corners={c_pass}/{c_total} endurance={done}/1050 ({8*done}B) in {time.monotonic()-e_t0:.2f}s final_disarm={dis_end}", flush=True)
    finally:
        uart.close()
finally:
    for p in (ARM, FAULT, MOSI, SCLK, CS):
        try:
            gw(h, p, 0)
        except Exception:
            pass
    lgpio.gpiochip_close(h)
