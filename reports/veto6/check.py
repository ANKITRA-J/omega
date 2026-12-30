"""Audit the two distinct campaigns without access to a simulator."""
import ast
from collections import Counter, defaultdict
import csv
from pathlib import Path
import re
from statistics import median
import sys
import zlib

HERE = Path(__file__).resolve().parent
if not __debug__:
    raise RuntimeError("Run with Python assertions enabled")


def historical():
    counts, latency = Counter(), Counter()
    cycles = 0
    for i in range(0, 10000, 2500):
        f = HERE.parent / "competition" / f"containment-{i}.log"
        log = f.read_text().splitlines()
        assert log[0] == f"Verilator paired audit seed=0xa617 + index, start={i}, count=2500"
        match = re.fullmatch(r"PASS pairs=2500 compared_cycles=(\d+) per_cause=(.*) trigger_to_irq=(.*)", log[-1])
        assert match, f.name
        cycles += int(match[1])
        cohort = ast.literal_eval(match[2])
        assert cohort == {c: 500 for c in range(1, 6)}, f.name
        counts.update(cohort)
        latency.update(ast.literal_eval(match[3]))
    assert cycles == 120871301 and latency == {9: 8000, 12: 2000}
    print("ARCHIVE simulation: 10000 pairs", cycles, "clocks")
    print("causes 1..6:", [counts[c] for c in range(1, 7)], "trigger_to_irq:", dict(latency))


def crc(data):
    # Reflect zlib input and output to check the engine's MSB-first recurrence.
    r = bytes(int(f"{b:08b}"[::-1], 2) for b in data)
    return int(f"{zlib.crc32(r) ^ 0xffffffff:032b}"[::-1], 2)


def windows(path, rows):
    with path.open() as f:
        captures = list(csv.DictReader(f))
    expected = [(i, t) for i, r in enumerate(rows[:6])
                for t in range(int(r["trigger"]) - 2, int(r["irq"]) + 4)]
    assert len(captures) == len(expected)
    for capture, (i, t) in zip(captures, expected):
        row = rows[i]
        assert (int(capture["index"]), int(capture["clock"])) == (i, t)
        assert int(capture["cause"]) == i + 1
        delta = t - int(row["trigger"])
        assert int(capture["from_trigger"]) == delta
        assert (int(capture["pads"], 16) >> 7) == int(delta >= 0)
        x, y = (int(capture[field], 16) for field in ("control", "probe"))
        assert not (x ^ y) & 0xFDDBDB and not (x >> 17) & 1
        relative = t - int(row["irq"])
        assert (y >> 17) & 1 == int(relative >= 0)
        assert y & 0x2020 == (0x2020 if relative < 0 else 0)
        if relative >= 0:
            assert y & 0x2424 == 0
        if i == 5:
            assert bool(y & 0x400) == (relative == -1) and not y & 4
    print(f"PASS {len(expected)} saved samples across six veto windows")


def audit(path):
    clocks = Counter()
    latencies = defaultdict(list)
    positions = Counter()
    with path.open() as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == 6000, len(rows)
    for i, row in enumerate(rows):
        assert int(row["index"]) == i and row["result"] == "PASS", row
        c, t = int(row["cause"]), int(row["target"])
        assert c == i % 6 + 1 and t == i // 6 % 4, i
        positions[c, t] += 1
        periods = [int(row[f"p{j}"]) for j in range(4)]
        assert all(48 <= p <= 160 for p in periods), i
        n, k = int(row["n"]), int(row["k"])
        assert 1 <= n <= 14 and 1 <= k <= 14, i
        samples = int(row["samples"])
        assert samples == 18 + 29 * sum(periods), i
        clocks[c] += samples
        trigger, irq = int(row["trigger"]), int(row["irq"])
        start = 18 + 29 * sum(periods[:t])
        assert 21 * periods[t] <= trigger - start < 26 * periods[t], i
        expected = 3 + n + {5: k, 6: 1}.get(c, 0)
        assert int(row["latency"]) == irq - trigger == expected, i
        assert int(row["release"]) == irq and int(row["release_delta"]) == 0, i
        assert int(row["p2_low"]) == (1 if c == 6 else n), i
        assert int(row["disturbed_transfers"]) == int(row["changed_samples"]) == 0, i
        data = bytes.fromhex(row["data"])
        assert len(data) == 4 and int(row["crc"], 16) == crc(data), i
        assert int(row["status"], 16) & ~128 == (c << 28 | 0x57), i
        trace = int(row["trace"], 16)
        assert trace >> 18 == ((c << 10) | (3 << 8) | (3 if c < 5 else 4)), i
        if c == 6:
            assert trace & 0xA4 == 0xA0, i
        latencies[c].append(irq - trigger)
    windows(path.with_name("windows.csv"), rows)
    print("VETO6 simulation: cause pairs samples trigger_to_irq_min p50 max")
    for c in range(1, 7):
        assert all(positions[c, t] == 250 for t in range(4))
        lat = latencies[c]
        print(c, len(lat), clocks[c], min(lat), median(lat), max(lat))
    print(f"PASS pairs={len(rows)} failed=0 cycles={sum(clocks.values())} transfers={4*len(rows)}")
    print("disturbed_transfers=0 changed_samples=0 release_minus_irq=0 policy_low_clocks=1")


if __name__ == "__main__":
    historical()
    audit(Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "pairs.csv")
