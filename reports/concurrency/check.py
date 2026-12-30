"""Recount the pin matrix without a simulator or the firmware generator."""
import csv
import hashlib
from itertools import groupby
from pathlib import Path
from statistics import median
import sys

if not __debug__:
    raise RuntimeError("Enable assertions")
path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent
names = ("solo two three four dual queue mixed solo_host mixed_host mixed_trace "
         "third_codec owner_solo owner_dual put_alone put_contended").split()
masks = dict(zip(names, [1,3,7,15,15,15,15,1,15,15,7,1,15,3,7]))
length = 12288


def records(filename):
    with (path / filename).open() as f:
        return list(csv.DictReader(f))


waves = {}
for row in records("waves.csv"):
    key = row["p0_sha256"]
    bits = "".join(format(x, "08b") for x in bytes.fromhex(row["msb_first"]))
    assert len(bits) == length and key not in waves and bits[0] == "0"
    assert hashlib.sha256(bytes(map(int, bits))).hexdigest() == key
    widths = [len(list(g)) for _, g in groupby(bits)]
    waves[key] = bits, widths

matrix = records("matrix.csv")
assert len(matrix) == 480 and set(waves) == {r["p0_sha256"] for r in matrix}
index = {(r["profile"], int(r["half"]), int(r["phase"])):r for r in matrix}
bus = iter(records("reads.csv"))
same = samples = edges = active = frozen = registers = 0
for half in (5, 8, 13, 31):
    spans, offsets, counts = [], [], []
    for phase in range(8):
        delay = 30 + phase
        ideal = ("0" * delay + ("1"*half + "0"*half) * (1+length//(2*half)))[:length]
        assert index["owner_solo", half, phase]["e0_crc"] == index["owner_dual", half, phase]["e0_crc"]
        for name in names:
            row = index[name, half, phase]
            status = 16 + masks[name] + {"third_codec": 0x80000040, "mixed_trace": 64}.get(name, 0)
            assert int(row["status"], 16) & ~128 == status
            bits, widths = waves[row["p0_sha256"]]
            assert widths[0] == delay
            intervals = widths[1:-1]
            skew, t = [], 0
            for j, width in enumerate(widths[:-1]):
                t += width
                skew.append(t - delay - half*j)
            n = len(skew)
            diff = sum(a != b for a,b in zip(bits, ideal))
            fields = "first edges min p50 max jitter delta_min delta_p50 delta_max edge_count_change diff_samples"
            assert [float(row[x]) for x in fields.split()] == [
                delay, n, min(intervals), median(intervals), max(intervals), max(intervals)-min(intervals),
                min(skew), median(skew), max(skew), n-len(range(delay,length,half)), diff]
            if name == "put_contended":
                assert diff > 0 and n < len(range(delay,length,half))
                spans.extend(intervals)
                offsets.extend(skew)
                counts.append(n)
            else:
                assert bits == ideal, (name, half, phase)
                if name != "solo":
                    same += 1
                    samples += length
                    edges += n
            requests = 20 if name in ("solo_host","mixed_host","mixed_trace") else 0
            assert int(row["requests"]) == requests
            for i in range(requests):
                reply = next(bus)
                addr = ("0","4","5","trace","trace")[i % 5]
                assert [reply[k] for k in ("profile","half","phase","request","index")] == [
                    name, str(half), str(phase), str(i), addr]
                value = int(reply["reply"], 16)
                if addr == "trace":
                    if name == "mixed_trace":
                        assert value == 0xfc000000
                        frozen += 1
                    else:
                        assert value == 0xffffffff
                        active += 1
                else:
                    registers += 1
                    if addr == "0":
                        assert value & ~128 == status
                    elif addr == "5":
                        assert value >> 9 == 5
                    elif name != "solo_host":
                        assert value >> 25 & 7 in (3,4)
    print(f"contended half={half} min={min(spans)} p50={median(spans)} max={max(spans)} "
          f"jitter={max(spans)-min(spans)} max_edge_lag={max(offsets)} edges={min(counts)}..{max(counts)}")
assert next(bus, None) is None
print(f"PASS captures={len(matrix)} baseline=32 unchanged={same} changed=32 "
      f"unchanged_comparison_samples={samples} unchanged_edges={edges}")
print(f"PASS register_reads={registers} trace_while_recording_unavailable={active} trace_frozen_valid={frozen}")
