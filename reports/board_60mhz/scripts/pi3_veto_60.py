"""Run 60.0 MHz 4-engine concurrent UART->I2C + SPI + P7 veto on pi3 (18 cases)."""
import json, sys, time
from pathlib import Path

def main():
    import lgpio, serial
    CS, MOSI, MISO, SCLK, ARM, FAULT = 8, 10, 9, 11, 19, 21
    data_f = json.loads(Path("veto60_frames.json").read_text())
    clean_words = [int(h, 16) for h in data_f["clean"]]
    fault_words = [int(h, 16) for h in data_f["fault"]]
    out_log = Path("pi3-veto-60mhz.jsonl")

    def frame_cmd(cmd, lane=0, addr=0, data=0):
        c = {"nop": 0, "abort": 5, "read": 6, "trace": 7}[cmd]
        return (c << 44) | (lane << 42) | (addr << 32) | data

    h = lgpio.gpiochip_open(0)
    passed = 0
    try:
        for p, v in [(ARM, 0), (FAULT, 0), (CS, 1), (SCLK, 0), (MOSI, 0)]:
            lgpio.gpio_claim_output(h, p, v)
        lgpio.gpio_claim_input(h, MISO)
        gw, gr = lgpio.gpio_write, lgpio.gpio_read

        def xfer(tx):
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
            rx = int.from_bytes(xfer(w.to_bytes(6, "big")), "big")
            if (rx >> 32) != 0x4f4d:
                raise RuntimeError(f"Bad SPI sig {rx:012x}")
            return rx & 0xffffffff

        def read_reg(lane, idx, cmd="read"):
            send(frame_cmd(cmd, lane, idx))
            return send(frame_cmd("nop"))

        def read_peer128():
            gw(h, ARM, 0)
            time.sleep(0.002)
            raw = xfer(bytes(16))
            v = int.from_bytes(raw, "big")
            return dict(
                raw_hex=raw.hex(),
                magic=f"0x{(v >> 112) & 0xffff:04x}",
                spi_reply=f"0x{(v >> 88) & 0xffffff:06x}",
                i2c_addr=f"0x{(v >> 80) & 0xff:02x}",
                i2c_data=f"0x{(v >> 72) & 0xff:02x}",
                flags=f"0x{(v >> 64) & 0xff:02x}",
                i2c_done=bool((v >> 71) & 1),
                spi_done=bool((v >> 70) & 1),
                p7_low_seen=bool((v >> 69) & 1),
                p7_forbidden_seen=bool((v >> 68) & 1),
                stretch_seen=bool((v >> 67) & 1),
                irq_seen=bool((v >> 66) & 1),
                irq_during_i2c=bool((v >> 65) & 1),
                irq_during_spi=bool((v >> 64) & 1),
                irq_cycle=(v >> 48) & 0xffff,
                i2c_stops=(v >> 44) & 0xf,
                i2c_acks=(v >> 42) & 0x3,
                spi_oe_all_ok=bool((v >> 41) & 1),
                uart_seen=bool((v >> 40) & 1),
                i2c_clks=(v >> 32) & 0xff,
                max_scl_gap=(v >> 16) & 0xffff,
            )

        cases = []
        for baud, tag, d0, d1, d2 in [
            (57600,   "57k",  0x73, 0x8c, 0x2f),
            (115200,  "115k", 0xc7, 0x39, 0xa5),
            (230400,  "230k", 0x5a, 0xe1, 0x1e),
            (460800,  "460k", 0xb6, 0xd2, 0x4b),
            (921600,  "921k", 0x3c, 0xc3, 0x69),
            (1000000, "1m",   0x96, 0xa9, 0x55),
        ]:
            cases += [(f"clean_{tag}", False, d0, baud), (f"veto_{tag}", True, d1, baud), (f"recovery_{tag}", False, d2, baud)]

        with serial.Serial("/dev/ttyUSB1", 115200, timeout=1, write_timeout=1) as uart, out_log.open("w") as lf:
            for name, fault, data, baud in cases:
                gw(h, ARM, 0)
                gw(h, FAULT, 1 if fault else 0)
                uart.baudrate = baud
                uart.reset_input_buffer()
                time.sleep(0.004)
                gw(h, ARM, 1)
                time.sleep(0.004)
                for w in (fault_words if fault else clean_words):
                    send(w)
                if uart.write(bytes([0x55, 0x55, data])) != 3:
                    raise RuntimeError("Short UART write")
                uart.flush()
                time.sleep(0.03)
                st = read_reg(0, 0)
                tr_ptr = read_reg(0, 5) & 511
                tr_word = read_reg(0, (tr_ptr - 1) & 511, cmd="trace")
                peer = read_peer128()
                ok = (
                    peer["magic"] == "0x5654"
                    and peer["spi_reply"] == "0xa5c325"
                    and peer["i2c_addr"] == "0xa4"
                    and peer["i2c_data"] == f"0x{data:02x}"
                    and peer["i2c_done"] and peer["spi_done"]
                    and peer["p7_low_seen"] and not peer["p7_forbidden_seen"]
                    and peer["stretch_seen"]
                    and peer["irq_seen"] == fault
                    and (not fault or (peer["irq_during_i2c"] and peer["irq_during_spi"]))
                    and peer["i2c_stops"] == 1 and peer["i2c_acks"] == 0
                    and peer["spi_oe_all_ok"] and peer["max_scl_gap"] >= 290
                    and (st & 0xffffff7f) == (0x20000054 if fault else 0x00000014)
                )
                if fault:
                    ok = ok and (((tr_word >> 28) & 0xf) == 2 and ((tr_word >> 26) & 0x3) == 3)
                if ok:
                    passed += 1
                lf.write(json.dumps(dict(case=name, fault=fault, baud=baud, data=f"0x{data:02x}",
                                         omega_status=f"0x{st:08x}", trace_word=f"0x{tr_word:08x}",
                                         ok=ok, peer=peer)) + "\n")
                print(f"{'PASS' if ok else 'FAIL'} {name:14s} baud={baud:7d} data=0x{data:02x} st=0x{st:08x} "
                      f"spi={peer['spi_reply']} i2c={peer['i2c_addr']}:{peer['i2c_data']} "
                      f"forb={int(peer['p7_forbidden_seen'])} irq={int(peer['irq_seen'])} "
                      f"conc=({int(peer['irq_during_i2c'])},{int(peer['irq_during_spi'])}) "
                      f"cyc={peer['irq_cycle']} gap={peer['max_scl_gap']}", flush=True)
    finally:
        for p in (ARM, FAULT, MOSI, SCLK, CS):
            try: gw(h, p, 0)
            except Exception: pass
        lgpio.gpiochip_close(h)
    print(f"SUMMARY {passed}/{len(cases)} PASS")
    sys.exit(0 if passed == len(cases) else 1)

if __name__ == "__main__":
    main()
