#!/usr/bin/env python3
"""Independent sealed blind signal generator & hardware capture runner (pi3).

Generates 30 cryptographically-randomized trials across 5 distinct families over
REAL physical copper wires into unmodified frozen Omega (554737d):
  - P5 (A9, FTDI FT2232H /dev/ttyUSB1): 6 unknown UART baud+byte frames
  - P4 (JA8/B18, Pi BCM 21):            6 PWM, 6 Manchester, 6 PW-code, 6 neg (3 idle, 3 glitch)

Commits SHA-256 of truth.json BEFORE running, and writes ONLY raw Omega
512-word trace SRAM dumps to raw_traces.jsonl (no labels leaked).
"""
import argparse, hashlib, json, pathlib, secrets, time
import lgpio, serial

CE0, MOSI, MISO, SCLK = 8, 10, 9, 11
ARM, STIM = 19, 21


class HostSPI:
    def __init__(self):
        self.h = lgpio.gpiochip_open(0)
        for p, v in ((CE0, 1), (MOSI, 0), (SCLK, 0), (ARM, 0), (STIM, 0)):
            lgpio.gpio_claim_output(self.h, p, v)
        lgpio.gpio_claim_input(self.h, MISO)

    def close(self):
        for p in (STIM, ARM, CE0, MOSI, SCLK):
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

    def xfer_48(self, word):
        tx = word.to_bytes(6, "big")
        rx = 0
        lgpio.gpio_write(self.h, CE0, 0)
        for b in tx:
            for bit in range(7, -1, -1):
                lgpio.gpio_write(self.h, MOSI, (b >> bit) & 1)
                lgpio.gpio_write(self.h, SCLK, 1)
                rx = (rx << 1) | lgpio.gpio_read(self.h, MISO)
                lgpio.gpio_write(self.h, SCLK, 0)
        lgpio.gpio_write(self.h, MOSI, 0)
        lgpio.gpio_write(self.h, CE0, 1)
        return rx

    def read_reg(self, lane, idx):
        self.xfer_48((0x6 << 44) | (lane << 42) | (idx << 32))
        return self.xfer_48(0) & 0xFFFFFFFF

    def read_trace(self, idx):
        self.xfer_48((0x7 << 44) | (idx << 32))
        return self.xfer_48(0) & 0xFFFFFFFF


def busy_wait_until(t_ns):
    while time.perf_counter_ns() < t_ns:
        pass


def emit_gpio_segments(h, segs):
    """segs: list of (level, duration_us)."""
    t = time.perf_counter_ns()
    for lvl, dur_us in segs:
        lgpio.gpio_write(h, STIM, 1 if lvl else 0)
        t += int(dur_us * 1000)
        busy_wait_until(t)
    lgpio.gpio_write(h, STIM, 0)


def make_trials():
    rng = secrets.SystemRandom()
    trials = []
    # 6 UART (random baud from 6 rates, random byte excluding 0x55/0x00/0xff)
    bauds = [19200, 38400, 57600, 115200, 230400, 460800]
    rng.shuffle(bauds)
    for b in bauds:
        val = rng.choice([x for x in range(1, 255) if x != 0x55])
        trials.append({"family": "uart", "baud": b, "byte": val})
    # 6 PWM (50..300 us period? Use 200..400 us so Linux jitter << pulse width!)
    pwms = [(240, 25), (280, 50), (320, 75), (360, 25), (400, 50), (300, 75)]
    for per, duty in pwms:
        trials.append({"family": "pwm", "period_us": per, "duty_pct": duty, "cycles": 6})
    # 6 Manchester (half-bit T in {80, 100, 120} us, random byte; IEEE 802.3: 0->10, 1->01)
    for T in (80, 100, 120, 80, 100, 120):
        val = rng.randint(1, 254)
        trials.append({"family": "manchester", "half_us": T, "byte": val})
    # 6 PW-code (6-bit word: bit 0 = 60 us high, bit 1 = 220 us high, fixed 120 us low)
    # Ensure at least one 0 and one 1 so bimodal encoding is identifiable.
    for _ in range(6):
        val = rng.choice([x for x in range(1, 63) if bin(x).count("1") in (2, 3, 4)])
        trials.append({"family": "pw_code", "bits": 6, "word": val, "lo_us": 120, "hi0_us": 60, "hi1_us": 220})
    # 6 negatives: 3 silent idle, 3 isolated single pulse glitch
    for _ in range(3):
        trials.append({"family": "idle"})
    for w in (60, 120, 200):
        trials.append({"family": "glitch", "width_us": w})
    rng.shuffle(trials)
    for i, t in enumerate(trials):
        t["id"] = i
    return trials


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hex", default="blind_listen.hex")
    ap.add_argument("--uart", default="/dev/ttyUSB1")
    ap.add_argument("--outdir", default="blind_out")
    args = ap.parse_args()

    out = pathlib.Path(args.outdir)
    out.mkdir(parents=True, exist_ok=True)
    frames = [int(ln.strip(), 16) for ln in open(args.hex) if ln.strip()]
    # Last frame is OM_HOST_RUN; load everything up to SEAL before firing wire stimulus.
    load_frames, run_frame = frames[:-1], frames[-1]

    trials = make_trials()
    truth_bytes = (json.dumps(trials, indent=2) + "\n").encode()
    (out / "truth.json").write_bytes(truth_bytes)
    truth_sha = hashlib.sha256(truth_bytes).hexdigest()
    (out / "truth_sealed.sha256").write_text(f"{truth_sha}  truth.json\n")
    print(f"SEALED truth.json SHA-256: {truth_sha} ({len(trials)} trials)", flush=True)

    spi = HostSPI()
    ser = serial.Serial(args.uart, baudrate=115200, timeout=0.1)
    try:
        lgpio.gpio_write(spi.h, ARM, 1)
        lgpio.gpio_write(spi.h, STIM, 0)
        time.sleep(0.01)

        raw_path = out / "raw_traces.jsonl"
        with raw_path.open("w") as rf:
            for t in trials:
                if t["family"] == "uart":
                    ser.baudrate = t["baud"]
                    time.sleep(0.002)
                # Load unmodified Omega listener up to SEAL
                for w in load_frames:
                    spi.xfer_48(w)
                # Small lead so UART baud switch settles, then RUN + immediate wire stimulus!
                spi.xfer_48(run_frame)
                fam = t["family"]
                if fam == "uart":
                    ser.write(bytes([t["byte"]]))
                    ser.flush()
                elif fam == "pwm":
                    hi = t["period_us"] * t["duty_pct"] / 100.0
                    lo = t["period_us"] - hi
                    segs = []
                    for _ in range(t["cycles"]):
                        segs += [(1, hi), (0, lo)]
                    emit_gpio_segments(spi.h, segs)
                elif fam == "manchester":
                    # Lead-in: stay low until bit 0, send 8 bits LSB-first (0->10, 1->01), then return low.
                    T = t["half_us"]
                    segs = []
                    for b in range(8):
                        bit = (t["byte"] >> b) & 1
                        segs += [(0, T), (1, T)] if bit else [(1, T), (0, T)]
                    # Append trailing low sentinel
                    segs.append((0, T))
                    emit_gpio_segments(spi.h, segs)
                elif fam == "pw_code":
                    segs = []
                    for b in range(t["bits"]):
                        bit = (t["word"] >> b) & 1
                        segs += [(1, t["hi1_us"] if bit else t["hi0_us"]), (0, t["lo_us"])]
                    emit_gpio_segments(spi.h, segs)
                elif fam == "glitch":
                    emit_gpio_segments(spi.h, [(1, t["width_us"]), (0, 50)])
                elif fam == "idle":
                    pass

                # Wait past the ~7.4 ms Omega hardware capture window so E0 halts cleanly
                time.sleep(0.014)
                st = spi.read_reg(0, 0)
                r5 = spi.read_reg(0, 5)
                wrapped = bool(st & (1 << 7))
                running = st & 0xF
                wrptr = r5 & 0x1FF
                count = 512 if wrapped else wrptr
                entries = [spi.read_trace(i) for i in range(count)]
                # Reorder oldest-first if wrapped
                if wrapped:
                    entries = entries[wrptr:] + entries[:wrptr]
                rec = {
                    "id": t["id"],
                    "clock_hz": 36000000,
                    "status": f"0x{st:08x}",
                    "running": running,
                    "wrapped": wrapped,
                    "wrptr": wrptr,
                    "entries": entries,
                }
                rf.write(json.dumps(rec) + "\n")
                rf.flush()
                print(f"captured trial {t['id']:2d}/30  entries={len(entries):3d} wrapped={int(wrapped)} running={running}", flush=True)

        raw_sha = hashlib.sha256(raw_path.read_bytes()).hexdigest()
        (out / "raw_traces.sha256").write_text(f"{raw_sha}  raw_traces.jsonl\n")
        print(f"RAW TRACES SHA-256: {raw_sha}", flush=True)
    finally:
        ser.close()
        spi.close()


if __name__ == "__main__":
    main()
