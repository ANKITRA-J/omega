import hashlib
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path("tools").resolve()))
from multibus import workload
from omega import frame, image, assemble

# Add scale 10 wake window (2.68 s @ 25 MHz) so SPI->USB turnaround never times out.
# E0 & E1 consume one wake 0x55 byte (5 falling/rising pairs) before the real 0x55 + data.
# E2 & E3 wait under scale 10 until I2C START drops P5/P6/P3.
WAKE_RX = """scale 10
count 5
wake: seek 4 0 16
seek 4 1 16
loop wake
scale 0
"""


def veto_frames(fault):
    code, cfg = workload(fault)
    code[0] = WAKE_RX + code[0].replace("jmp again", "halt", 1)
    code[1] = WAKE_RX + code[1]
    # Keep scale 10 across every CS idle wait on E2 so host SPI readback never hits 2.6ms timeout.
    code[2] = code[2].replace("next: seek 3 0 16", "next: scale 10\nseek 3 0 16\nscale 0", 1)
    # E3 waits on P5/P6/P3 under scale 10, then restores scale 0 before pin 7 low @8
    code[3] = "scale 10\n" + code[3].replace("pin 7 low @8", "scale 0\npin 7 low @8", 1)
    for k in range(4):
        n = len(assemble(code[k]))
        assert n <= 256, f"E{k} overflow: {n}"
    return [frame("abort")] + image(code, cfg)


def run_live():
    import lgpio
    import serial
    CS, MOSI, MISO, SCLK, ARM, FAULT = 8, 10, 9, 11, 19, 21
    out_dir = Path("build/board")
    out_dir.mkdir(parents=True, exist_ok=True)
    out_log = out_dir / "pi3-concurrent-veto.jsonl"
    bit_p = Path("build/arty_veto/omega-arty-veto.bit")
    bit_sha = hashlib.sha256(bit_p.read_bytes()).hexdigest() if bit_p.exists() else "unknown"

    clean_words = veto_frames(False)
    fault_words = veto_frames(True)
    print(f"Frames: clean={len(clean_words)}, fault={len(fault_words)}", flush=True)

    h = lgpio.gpiochip_open(0)
    try:
        for p, v in [(ARM, 0), (FAULT, 0), (CS, 1), (SCLK, 0), (MOSI, 0)]:
            lgpio.gpio_claim_output(h, p, v)
        lgpio.gpio_claim_input(h, MISO)
        gw, gr = lgpio.gpio_write, lgpio.gpio_read

        def xfer_bytes(tx):
            gw(h, CS, 0)
            rx = bytearray(len(tx))
            for bi, b in enumerate(tx):
                rb = 0
                for k in range(7, -1, -1):
                    gw(h, MOSI, (b >> k) & 1)
                    gw(h, SCLK, 1)
                    rb = (rb << 1) | gr(h, MISO)
                    gw(h, SCLK, 0)
                rx[bi] = rb
            gw(h, CS, 1)
            return bytes(rx)

        def send(w):
            rx = int.from_bytes(xfer_bytes(w.to_bytes(6, "big")), "big")
            if (rx >> 32) != 0x4F4D:
                raise RuntimeError(f"Invalid SPI reply header {rx:012x}")
            return rx & 0xFFFFFFFF

        def read_reg(lane, idx, cmd="read"):
            send(frame(cmd, lane, idx))
            return send(frame("nop"))

        def read_peer128():
            gw(h, ARM, 0)
            time.sleep(0.002)
            raw = xfer_bytes(bytes(16))
            v = int.from_bytes(raw, "big")
            return {
                "raw_hex": raw.hex(),
                "magic": f"0x{(v >> 112) & 0xffff:04x}",
                "spi_reply": f"0x{(v >> 88) & 0xffffff:06x}",
                "i2c_addr": f"0x{(v >> 80) & 0xff:02x}",
                "i2c_data": f"0x{(v >> 72) & 0xff:02x}",
                "flags": f"0x{(v >> 64) & 0xff:02x}",
                "i2c_done": bool((v >> 71) & 1),
                "spi_done": bool((v >> 70) & 1),
                "p7_low_seen": bool((v >> 69) & 1),
                "p7_forbidden_seen": bool((v >> 68) & 1),
                "stretch_seen": bool((v >> 67) & 1),
                "irq_seen": bool((v >> 66) & 1),
                "irq_during_i2c": bool((v >> 65) & 1),
                "irq_during_spi": bool((v >> 64) & 1),
                "irq_cycle": (v >> 48) & 0xFFFF,
                "i2c_stops": (v >> 44) & 0xF,
                "i2c_acks": (v >> 42) & 0x3,
                "spi_oe_all_ok": bool((v >> 41) & 1),
                "uart_seen": bool((v >> 40) & 1),
                "i2c_clks": (v >> 32) & 0xFF,
                "max_scl_gap": (v >> 16) & 0xFFFF,
                "tail": f"0x{v & 0xffff:04x}",
            }

        cases = [
            ("clean", False, 0xC7, 115200),
            ("veto", True, 0x39, 115200),
            ("recovery", False, 0xA5, 115200),
            ("clean_230k", False, 0x5A, 230400),
            ("veto_230k", True, 0xE1, 230400),
            ("recovery_230k", False, 0x1E, 230400),
            ("clean_460k", False, 0xB6, 460800),
            ("veto_460k", True, 0xD2, 460800),
            ("recovery_460k", False, 0x4B, 460800),
            ("clean_57k", False, 0x73, 57600),
            ("veto_57k", True, 0x8C, 57600),
            ("recovery_57k", False, 0x2F, 57600),
        ]

        with serial.Serial("/dev/ttyUSB1", 115200, timeout=1, write_timeout=1) as uart, open(out_log, "w") as lf:
            def emit(ev, **kw):
                row = {"event": ev, "utc": datetime.now(timezone.utc).isoformat(timespec="milliseconds"), **kw}
                lf.write(json.dumps(row) + "\n")
                lf.flush()
                return row

            emit("start", board="pi3", fpga="xc7a35t (idcode 0x362d093)",
                 bitstream_sha256=bit_sha, cases=len(cases),
                 transport="lgpio bit-bang SPI mode 0 + /dev/ttyUSB1 + on-FPGA I2C/SPI/P7 peer")

            passed = 0
            for name, fault, data, baud in cases:
                gw(h, ARM, 0)
                gw(h, FAULT, 1 if fault else 0)
                uart.baudrate = baud
                uart.reset_input_buffer()
                time.sleep(0.005)
                gw(h, ARM, 1)
                time.sleep(0.005)
                for w in (fault_words if fault else clean_words):
                    send(w)
                # Send wake 0x55, then training 0x55, then payload byte
                if uart.write(bytes([0x55, 0x55, data])) != 3:
                    raise RuntimeError("Short UART write")
                uart.flush()
                time.sleep(0.05)
                omega_st = read_reg(0, 0)
                tr_raw = read_reg(0, 5)
                tr_ptr = tr_raw & 511
                trace_word = read_reg(0, (tr_ptr - 1) & 511, cmd="trace")
                peer = read_peer128()

                ok = (
                    peer["magic"] == "0x5654"
                    and peer["spi_reply"] == "0xa5c325"
                    and peer["i2c_addr"] == "0xa4"
                    and peer["i2c_data"] == f"0x{data:02x}"
                    and peer["i2c_done"]
                    and peer["spi_done"]
                    and peer["p7_low_seen"]
                    and not peer["p7_forbidden_seen"]
                    and peer["stretch_seen"]
                    and peer["irq_seen"] == fault
                    and (not fault or (peer["irq_during_i2c"] and peer["irq_during_spi"]))
                    and peer["i2c_stops"] == 1
                    and peer["i2c_acks"] == 0
                    and peer["spi_oe_all_ok"]
                    and peer["max_scl_gap"] >= 290
                    and (omega_st & 0xFFFFFF7F) == (0x20000054 if fault else 0x00000014)
                )
                if fault:
                    cause = (trace_word >> 28) & 0xF
                    eng = (trace_word >> 26) & 0x3
                    pc = (trace_word >> 18) & 0xFF
                    ok = ok and (cause == 2 and eng == 3)
                row = emit("pass" if ok else "fail", case=name, fault=fault, baud=baud,
                           data=f"0x{data:02x}", omega_status=f"0x{omega_st:08x}",
                           trace_ptr=tr_ptr, trace_word=f"0x{trace_word:08x}", peer=peer)
                print(f"{'PASS' if ok else 'FAIL'} {name:14s} baud={baud:6d} data=0x{data:02x} st=0x{omega_st:08x} "
                      f"spi={peer['spi_reply']} i2c={peer['i2c_addr']}:{peer['i2c_data']} "
                      f"p7_forb={int(peer['p7_forbidden_seen'])} irq={int(peer['irq_seen'])} "
                      f"conc=({int(peer['irq_during_i2c'])},{int(peer['irq_during_spi'])}) "
                      f"cyc={peer['irq_cycle']} gap={peer['max_scl_gap']}", flush=True)
                if not ok:
                    raise RuntimeError(f"Case failed: {json.dumps(row)}")
                passed += 1

            emit("complete", passed=passed, total=len(cases))
            print(f"COMPLETE {passed}/{len(cases)} concurrent-veto hardware cases PASS", flush=True)
    finally:
        for p in (ARM, FAULT, MOSI, SCLK, CS):
            try:
                gw(h, p, 0)
            except Exception:
                pass
        lgpio.gpiochip_close(h)


if __name__ == "__main__":
    run_live()
