"""Compare complete P0 waveforms at fixed offsets from RUN. RTL simulation only."""
import csv
import ctypes as ct
import hashlib
from pathlib import Path
from statistics import median
import sys

if not __debug__:
    raise RuntimeError("Enable assertions")
ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "build/concurrency"
sys.path.insert(0, str(ROOT / "tools"))
from omega import frame, image, pin

lib = ct.CDLL(str(OUT / "omega.so"))
lib.omega_reset.argtypes = [ct.c_uint8]
lib.omega_reset.restype = None
lib.omega_frame.argtypes = [ct.c_uint64]
lib.omega_frame.restype = ct.c_uint64
lib.observe_ui.argtypes = [ct.c_char_p, ct.POINTER(ct.c_uint32), ct.c_int]
lib.observe_ui.restype = None
N = 12288
HALVES = (5, 8, 13, 31)
PHASES = range(8)
PROFILES = ("solo", "two", "three", "four", "dual", "queue", "mixed",
            "solo_host", "mixed_host", "mixed_trace", "third_codec",
            "owner_solo", "owner_dual", "put_alone", "put_contended")


def send(word):
    result = lib.omega_frame(word)
    assert result >> 32 == 0x4f4d
    return result & 0xffffffff


def read(addr, lane=0):
    send(frame("read", lane, addr))
    return send(0)


def load(programs, config):
    lib.omega_reset(0)
    for word in image(programs, config):
        send(word)


def setup(name, h, phase):
    dependent = name.startswith("put_")
    e0 = (f"pin 0 low @{32+phase}\nrise: pin 0 high @{h}\n"
          f"pin 0 low @{h-4}\n" + ("put 1 data tx" if dependent else "nop") + "\njmp rise")
    code = {0: e0}
    cfg = [(0, j, pin(j, "pp")) for j in range(4)]
    if name.startswith("owner_"):
        code[0] = e0.replace("nop", "codec crc 0")
        cfg.append((0, 40, 4))
        if name == "owner_dual":
            cfg += [(1, 40, 5), (1, 43, 0x02010201)]
            code[1] = "run: imm 128\ncodec manchester 1\njmp run"
            code[2] = "run: put 3 data tx\njmp run"
            code[3] = "run: get\npin 3 high @5\npin 3 low @5\njmp run"
    elif dependent:
        code[1] = "loop: get\ndelay 5\njmp loop"
        if name == "put_contended":
            code[2] = "loop: put 1 data tx\njmp loop"
    else:
        for j in range(1, {"solo": 1, "solo_host": 1, "two": 2, "three": 3}.get(name, 4)):
            code[j] = f"again: pin {j} high @{j}\npin {j} low @{j+2}\njmp again"
        queue = name in ("queue", "mixed", "mixed_host", "mixed_trace")
        codecs = name in ("dual", "mixed", "mixed_host", "mixed_trace", "third_codec")
        if codecs or queue:
            for j in (1, 2):
                seq = ["again: nop"]
                if codecs:
                    cfg += [(j-1, 40, 4+j), (j-1, 43, 0x02010201)]
                    seq += [f"imm {128 if j == 1 else 0}", f"codec manchester {j}"]
                if queue:
                    seq += [f"imm {j-1}", "put 3 data tx"]
                code[j] = "\n".join(seq + ["jmp again"])
        if queue:
            code[3] = "drain: get\nout 3 lsb pp @13\njmp drain"
        if name == "mixed_trace":
            # Freeze the recorder on P7 low, no policy abort. All lanes still run.
            cfg.append((0, 16, 0x90010080))
        if name == "third_codec":
            code[3] = "delay 512\ncodec crc 3\nhalt"
    return code, cfg


def host_word(word):
    ui = bytearray()
    for b in reversed(range(48)):
        m = ((word >> b) & 1) << 2
        ui.extend([m]*3 + [m+2]*3)
    ui.extend([0]*3 + [1]*8)
    return ui


def sample(name, phase):
    requests = []
    ui = bytearray([1] * (4 * phase))
    if name.endswith(("_host", "_trace")):
        # Queue occupancy, status, length/pointer and TRACE while engines execute.
        for addr in (0, 4, 5, "trace", "trace") * 4:
            cmd = frame("trace", addr=0) if addr == "trace" else frame("read", addr=addr)
            ui.extend(host_word(cmd))
            requests.append((addr, len(ui)))
            ui.extend(host_word(0))
    assert len(ui) <= N
    ui.extend([1] * (N-len(ui)))
    outputs = (ct.c_uint32 * N)()
    lib.observe_ui(bytes(ui), outputs, N)
    result = []
    for addr, start in requests:
        word = 0
        for bit in range(48):
            word = word * 2 + ((outputs[start + bit*6 + 2] >> 16) & 1)
        assert word >> 32 == 0x4f4d, hex(word)
        result.append((addr, word & 0xffffffff))
    return outputs, result


def changes(samples, bit):
    return [t for t in range(1, len(samples)) if (samples[t] ^ samples[t-1]) & bit]


def observe(name, h, phase):
    code, cfg = setup(name, h, phase)
    load(code, cfg)
    waves, replies = sample(name, phase)
    status, fill = read(0), (read(4) >> 16) & 4095
    expected = 0x10 | ((1 << len(code))-1)
    if name == "mixed_trace":
        expected |= 0x40
    if name == "third_codec":
        expected = 0x80000057
    assert status & ~128 == expected, (name, hex(status))
    for t, word in enumerate(waves):
        if name != "third_codec":
            assert bool(word & 0x20000) == (name == "mixed_trace"), (name, t)
        assert word & 0x100, (name, t, "P0 released")
    if name == "third_codec":
        assert not waves[0] & 0x20000 and waves[-1] & 0x20000
        send(frame("trace", addr=(read(5)-1) & 511))
        assert send(0) >> 26 == 0b100011  # exception 8 on E3
    edges = [len(changes(waves, 1 << j)) for j in (1, 2, 3)]
    crc = read(7) if name.startswith("owner_") else 0
    if name.startswith("owner_"):
        assert crc not in (0, 0xffffffff)
    for j in range(1, len(code)):
        if (name.startswith("put_") or (name == "queue" and j < 3)
                or (name == "third_codec" and j == 3) or (name == "owner_dual" and j == 2)):
            continue
        assert edges[j-1] > 600, (name, j, edges)
    used = fill >> 9
    if name in ("queue", "mixed", "mixed_host", "mixed_trace"):
        # P3 is driven by received tokens. Check both writers and exact cadence.
        ts = changes(waves, 8)
        assert all(b-a == 17 for a, b in zip(ts, ts[1:])) and used in (3, 4)
        assert not fill & 511
    if name == "put_contended":
        assert (fill >> 3) & 7 in (3, 4)
    for addr, val in replies:
        if addr == 0:
            assert val & ~128 == expected
        elif addr == 4:
            assert (val >> 25 & 7) in ((0,) if name == "solo_host" else (3, 4))
        elif addr == 5:
            assert val >> 9 == 5
            if name == "mixed_trace":
                assert val & 511 == 1
        else:
            assert val == (0xfc000000 if name == "mixed_trace" else 0xffffffff), hex(val)
    return (bytes(v & 1 for v in waves), edges, status, fill, crc, replies)


def compare(ref, wave):
    a, b = changes(ref, 1), changes(wave, 1)
    steps = [y-x for x, y in zip(b, b[1:])]
    diffs = [y-x for x, y in zip(a, b)]
    mismatches = sum(x != y for x, y in zip(ref, wave))
    assert len(wave) == len(ref) == N and steps and diffs
    return [b[0], len(b), min(steps), median(steps), max(steps), max(steps)-min(steps),
            min(diffs), median(diffs), max(diffs), len(b)-len(a), mismatches]


def controls():
    # Two enabled blocks assigned to one engine must fail SEAL, then RUN stays idle.
    words = image({0: "pin 0 high\nhalt"}, [(0, 0, pin(0, "pp")), (0, 40, 4), (1, 40, 4)])
    lib.omega_reset(0)
    for word in words[:-2]:
        send(word)
    assert read(0) == 0
    send(words[-2])
    assert read(0) == 0x20
    send(words[-1])
    assert read(0) == 0x20 and read(8) == 0
    print("PASS duplicate codec assignment rejected at load, status=00000020")
    clean = observe("solo", 5, 0)[0]
    i = changes(clean, 1)[0]
    altered = clean[:i] + clean[i-1:i] + clean[i+1:]
    assert compare(clean, altered)[-5:] == [0, 0, 1, 0, 1]
    print("PASS one deliberately late edge detected, one changed sample")


def main():
    controls()
    with (OUT / "matrix.csv").open("w", newline="") as f, (OUT / "reads.csv").open("w", newline="") as g:
        writer = csv.writer(f, lineterminator="\n")
        bus = csv.writer(g, lineterminator="\n")
        writer.writerow(("profile half phase first edges min p50 max jitter delta_min delta_p50 "
                         "delta_max edge_count_change diff_samples p1_edges p2_edges p3_edges "
                         "status fills e0_crc requests p0_sha256").split())
        bus.writerow(["profile", "half", "phase", "request", "index", "reply"])
        saved = {}
        failed = 0
        for h in HALVES:
            for phase in PHASES:
                ref = None
                for name in PROFILES:
                    try:
                        wave, edges, status, fill, crc, replies = observe(name, h, phase)
                        if name == "solo":
                            ref = wave
                        metrics = compare(ref, wave)
                        key = hashlib.sha256(wave).hexdigest()
                        if key not in saved:
                            saved[key] = bytes(sum(wave[i+j] << (7-j) for j in range(8))
                                               for i in range(0, N, 8)).hex()
                        writer.writerow([name, h, phase, *metrics, *edges, f"{status:08x}",
                                         f"{fill:03x}", f"{crc:08x}", len(replies), key])
                        for index, (addr, value) in enumerate(replies):
                            bus.writerow([name, h, phase, index, addr, f"{value:08x}"])
                        if name == "put_contended":
                            assert metrics[-1] and metrics[4] > h
                        else:
                            assert metrics[2:6] == [h, h, h, 0] and metrics[-1] == 0
                    except Exception as exc:
                        failed += 1
                        print("FAIL", name, h, phase, repr(exc))
        with (OUT / "waves.csv").open("w", newline="") as stream:
            rows = csv.writer(stream, lineterminator="\n")
            rows.writerow(["p0_sha256", "msb_first"])
            rows.writerows(saved.items())
        print("profiles", len(PROFILES), "captures", len(PROFILES)*len(HALVES)*len(PHASES), "failures", failed)
        if failed:
            sys.exit(1)


if __name__ == "__main__":
    main()
