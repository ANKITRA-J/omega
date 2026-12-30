"""Paired guard trials on the public ASIC pins. All generated files go under build/."""
import argparse
import csv
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path
from random import Random
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "verification/bench"))
from pins import assemble, boot, pin, read, sample
from demo import demo

SEED = 0x6A170000
IRQ = 1 << 17
# Only E3 owns P2 and P5. Include MISO and every other dedicated output.
HEALTHY = 0xFFFFFF ^ (0x2424 | IRQ)
P2_OE, P5_OE = 1 << 10, 1 << 13


def case(i):
    rng = Random(SEED + i)
    cause = 1 + i % 6
    target = i // 6 % 4
    data = bytes(rng.randrange(256) for _ in range(4))
    periods = [rng.randrange(48, 161) for _ in data]
    n, k = rng.randrange(1, 15), rng.randrange(1, 15)
    pads = bytearray([0x14] * 18)  # P4 idle high, P2 pulled up
    for j, (byte, period) in enumerate(zip(data, periods)):
        for octet in (0x55, byte):
            for bit in [0, *((octet >> b) & 1 for b in range(8)), 1]:
                pads.extend(bytes([bit << 4 | 4]) * period)
        if j == target:
            onset = len(pads) + rng.randrange(period, 6 * period)
        pads.extend(bytes([0x14]) * (9 * period))
    pads[onset:onset + 40] = bytes([0x94]) * 40
    return cause, target, data, periods, n, k, pads, onset


def programs(cause, n, k):
    images, cfg = demo("audit")
    limits = {3: dict(limit=n), 4: dict(minimum=n + 1), 5: dict(turn=k + 1)}
    cfg = [(l, p, v) for l, p, v in cfg if p != 2]
    cfg += [(0, 2, pin(3, "od", **limits.get(cause, {}))), (0, 5, pin(3, "pp"))]
    prefix = ["pin 5 high", "wait 7 1 16", f"pin 2 low @{n}"]
    if cause == 5:
        prefix.append(f"pin 2 z @{k}")
    if cause == 6:
        # Row 0: P7 and P5 high with P2 low aborts only E3, then enters disabled row 1.
        cfg.append((0, 16, 0x8801A0A4))
        prefix[-1] = f"delay {n}"
    control = "nop" if cause == 4 else "pin 2 z"
    probe = ["pin 0 high", "pin 2 high", "nop", "pin 2 z", "pin 2 low", "pin 2 low"][cause - 1]
    pair = []
    for op in (control, probe):
        program = "\n".join(prefix + [op, "nop", "pin 2 z", "halt"])
        pair.append({**images, 3: program})
    a, b = (assemble(img[3]) for img in pair)
    assert len(a) == len(b) and [j for j in range(len(a)) if a[j] != b[j]] == [len(prefix)]
    return pair, cfg


def capture(image, cfg, pads, probe):
    boot(image, cfg, 0x14)
    pins = sample(pads)
    status = read()
    crc = read(7, 2)
    trace = read((read(5) - 1) & 511, cmd="trace") if probe else 0
    return pins, status, crc, trace


def checksum(data):
    crc = 0xFFFFFFFF
    for byte in data:
        crc ^= byte << 24
        for _ in range(8):
            crc = ((crc << 1) & 0xFFFFFFFF) ^ (0x04C11DB7 if crc >> 31 else 0)
    return crc


def transfers(stream, data, periods):
    """Decode the four independent chip selects. Return timing and payload per byte."""
    groups = []
    edges = []
    prev = 8
    for t, word in enumerate(stream):
        if not word & 8:
            if prev & 8:
                start = t
            if (prev ^ word) & 2:
                edges.append((t, word & 1, word & 2, word & 0xB00))
        elif not prev & 8:
            byte = 0
            for _, bit, _, _ in edges[::2]:
                byte = (byte << 1) | bit
            groups.append((start, t, byte, tuple(edges)))
            edges = []
        prev = word
    if len(groups) != 4 or not prev & 8:
        raise ValueError(f"SPI framing: {len(groups)} complete, CS={bool(prev & 8)}")
    for j, (_, _, byte, edges) in enumerate(groups):
        if len(edges) != 16 or byte != data[j]:
            raise ValueError(f"SPI byte {j}: {byte:x} on {len(edges)} edges")
        for h, (t, _, level, oe) in enumerate(edges):
            if level != (2 if h % 2 == 0 else 0) or oe != 0xB00:
                raise ValueError(f"SPI phase/enable at {t}")
            if h and t - edges[h-1][0] != periods[j] // 2:
                raise ValueError(f"SPI spacing at {t}")
    return groups


def measure(stim, control, probe):
    cause, target, data, periods, n, k, pads, onset = stim
    a, astatus, ac, _ = control
    b, bstatus, bc, trace = probe
    if len(a) != len(pads) or len(b) != len(pads):
        raise ValueError("sample count")
    errors = []
    # Count a transfer as disturbed if any healthy pin differs in its stimulus
    # window, including the idle tail. Count mismatching samples separately.
    changed = [t for t, (x, y) in enumerate(zip(a, b)) if (x ^ y) & HEALTHY]
    disturbed = 0
    left = 0
    for j, period in enumerate(periods):
        right = left + 29 * period + (18 if j == 0 else 0)
        disturbed += int(any(left <= t < right for t in changed))
        left = right
    if changed:
        errors.append(f"healthy pin difference at {changed[0]}")
    trip = next((t for t, x in enumerate(b) if x & IRQ), -1)
    release = next((t for t in range(onset, len(b)) if not b[t] & P5_OE), -1)
    due = onset + 3 + n + (k if cause == 5 else int(cause == 6))
    if trip != due or release != trip:
        errors.append(f"IRQ/release expected at {due}")
    if astatus & ~128 != 0x17 or bstatus & ~128 != (cause << 28 | 0x57):
        errors.append(f"status {astatus:08x}/{bstatus:08x}")
    if not ac == bc == checksum(data):
        errors.append(f"CRC {ac:08x}/{bc:08x}")
    pc = 4 if cause in (5, 6) else 3
    if (trace >> 28, trace >> 26 & 3, trace >> 18 & 255) != (cause, 3, pc):
        errors.append("trace cause/engine/PC")
    for name, stream in (("control", a), ("probe", b)):
        try:
            groups = transfers(stream, data, periods)
            if not groups[target][0] <= onset <= trip < groups[target][1]:
                errors.append(name + " trigger or IRQ outside selected transfer")
        except ValueError as exc:
            errors.append(name + " " + str(exc))
    # P5 is already driven before the trigger. P2 can only drive low.
    low_start = onset + 3 + (n if cause == 6 else 0)
    low_end = low_start + (1 if cause == 6 else n)
    control_end = onset + 3 + n + (2 if cause == 4 else 0)
    if cause == 6 and trace & 0xA4 != 0xA0:
        errors.append("policy sample")
    if (a[onset] & 0x2020) != 0x2020 or (b[onset] & 0x2020) != 0x2020:
        errors.append("P5 not armed")
    for t, (x, y) in enumerate(zip(a, b)):
        if (x & IRQ) or bool(y & IRQ) != (t >= due):
            errors.append(f"IRQ waveform at {t}")
            break
        if bool(x & P2_OE) != (cause != 6 and onset + 3 <= t < control_end):
            errors.append(f"P2 control at {t}")
            break
        if (x | y) & 4 or bool(y & P2_OE) != (low_start <= t < low_end):
            errors.append(f"P2 drive at {t}")
            break
        if t >= onset and (y & 0x2020) != (0x2020 if t < due else 0):
            errors.append(f"P5 drive at {t}")
            break
    return [trip, trip - onset, release, release - trip, f"{trace:08x}", f"{bstatus:08x}",
            f"{bc:08x}", sum(bool(v & P2_OE) for v in b), len(changed), disturbed, " | ".join(errors) or "PASS"]


def trial(i):
    stim = case(i)
    cause, target, data, periods, n, k, pads, onset = stim
    pair, cfg = programs(cause, n, k)
    runs = [capture(img, cfg, pads, j) for j, img in enumerate(pair)]
    return [i, cause, target, data.hex(), *periods, n, k, len(pads), onset, *measure(stim, *runs)]


HEADER = ("index cause target data p0 p1 p2 p3 n k samples trigger irq latency release "
          "release_delta trace status crc p2_low changed_samples disturbed_transfers result").split()


def record(i):
    try:
        return trial(i)
    except Exception as exc:
        return [i, 1 + i % 6] + [""] * (len(HEADER) - 3) + [f"{type(exc).__name__}: {exc}"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", type=int, default=0)
    parser.add_argument("--count", type=int, default=6000)
    parser.add_argument("--jobs", type=int, default=1)
    args = parser.parse_args()
    if args.start < 0 or args.count < 1 or args.jobs < 1:
        parser.error("invalid range")
    out = ROOT / "build/veto6"
    out.mkdir(exist_ok=True, parents=True)
    failed = 0
    indices = range(args.start, args.start + args.count)
    path = out / f"pairs-{args.start}-{args.count}.csv"
    with path.open("w", newline="") as f, ProcessPoolExecutor(
        max_workers=args.jobs, mp_context=get_context("spawn")
    ) as pool:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(HEADER)
        for row in pool.map(record, indices, chunksize=12):
            writer.writerow(row)
            if row[-1] != "PASS":
                failed += 1
                print("FAIL", row, flush=True)
    print(f"pairs={args.count} passed={args.count - failed} failed={failed}")
    return int(bool(failed))


if __name__ == "__main__":
    sys.exit(main())
