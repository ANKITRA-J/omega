"""Independently decode the published capture and recount the campaign logs.

Uses only Python's standard library. Run from any working directory.
"""
import ast
from bisect import bisect_right
from collections import Counter
import csv
from hashlib import sha256
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
REPORT = ROOT / 'reports/competition'


def check(condition, message):
    if not condition:
        raise ValueError(message)


def verify_manifest(path):
    lines = path.read_text().splitlines()
    seen = set()
    for line in lines:
        digest, name = line.split('  ', 1)
        check(name not in seen, f'Duplicate entry {name}')
        seen.add(name)
        check(sha256((ROOT / name).read_bytes()).hexdigest() == digest, f'Changed file {name}')
    check(seen, f'Empty manifest {path}')
    print(f'{path.name}: {len(seen)} files verified')


def byte(bits):
    check(len(bits) == 8, 'Incomplete byte')
    return sum(bit << (7-i) for i, bit in enumerate(bits))


def decode(path):
    with path.open() as f:
        rows = [tuple(map(int, row)) for row in list(csv.reader(f))[1:]]
    times = [r[0] for r in rows]
    check(times[0] == 0 and times == sorted(set(times)), 'Invalid timestamp order')
    check(all(pads & oe == drive & oe and not drive & oe & 0xe0
              for _, pads, drive, oe, _ in rows), 'Invalid pin drive')
    # Measure the first training pulse and sample two 8N1 characters at their centres.
    edges = [b[0] for a, b in zip(rows, rows[1:]) if (a[1] ^ b[1]) & 16]
    period = edges[1] - edges[0]
    bits = [rows[bisect_right(times, edges[0] + i*period + period//2) - 1][1] >> 4 & 1
            for i in range(20)]
    check(bits[::10] == [0, 0] and bits[9::10] == [1, 1], 'UART framing')
    training, payload = (byte(bits[i:i+8][::-1]) for i in (1, 11))
    check((training, period, payload) == (0x55, 97, 0xc7), 'UART input')

    replies, miso, sda, scl = [], [], [], []
    start = stop = trip = None
    for prev, row in zip(rows, rows[1:]):
        t, p, _, oe, irq = row
        old = prev[1]
        if (old ^ p) & 32 and old & p & 64:
            if p & 32:
                check(start is not None and stop is None, 'Unexpected STOP')
                stop = t
            else:
                check(start is None, 'Unexpected START')
                start = t
        if start is not None and stop is None and not old & 64 and p & 64:
            sda.append(p >> 5 & 1)
            scl.append(t)
        if not p & 8 and not old & 2 and p & 2:
            check(oe & 4, 'MISO released at sample')
            miso.append(p >> 2 & 1)
        if not old & 8 and p & 8:
            replies.append(byte(miso))
            miso = []
        if irq != prev[4]:
            check(irq == 1 and prev[3] & 128 and not oe & 128 and p & 128, 'P7 veto')
            check(not p & 8 and oe & 4 and start is not None and stop is None, 'Idle at IRQ')
            trip = t
        if irq:
            check(not oe & 128, 'P7 re-enabled')
    check(trip == 2197 and stop and start < trip < stop, 'IRQ or I2C window')
    check(len(sda) == 19 and not sda[8] and not sda[17] and not sda[18], 'ACK or STOP')
    check(byte(sda[:8]) == 0xa4 and byte(sda[9:17]) == payload, 'I2C address or data')
    check(scl[3] - scl[2] >= 290, 'Missing stretched SCL interval')
    check(replies == [0xa5, 0xc3, 0x25] and not miso, 'Unexpected SPI replies')
    print(f'UART {payload:02X} at {period} clocks/bit -> I2C 0x52, two ACKs, SPI {bytes(replies).hex()}, IRQ {trip}')


def recount():
    counts, latencies = Counter(), Counter()
    pairs = cycles = 0
    for start in range(0, 10000, 2500):
        data = (REPORT / f'containment-{start}.log').read_text()
        check(f'start={start}, count=2500' in data.splitlines()[0], 'Trial range')
        match = re.fullmatch(r'PASS pairs=(\d+) compared_cycles=(\d+) per_cause=(.*) trigger_to_irq=(.*)',
                             data.splitlines()[-1])
        check(match and int(match[1]) == 2500, 'Incomplete containment run')
        pairs += int(match[1])
        cycles += int(match[2])
        counts.update(ast.literal_eval(match[3]))
        latencies.update(ast.literal_eval(match[4]))
    check(counts == {i: 2000 for i in range(1, 6)} and latencies == {9: 8000, 12: 2000},
          'Incomplete cause or latency coverage')
    check(cycles == 120871301, 'Unexpected cycle total')
    print(f'{pairs:,} fault pairs, {cycles:,} compared cycles, {dict(latencies)} trigger-to-IRQ clocks')

    def mutants(suffix):
        with (REPORT / f'mutants-{suffix}.csv').open() as f:
            records = list(csv.DictReader(f))
        results = {r['sha256']: r['status'] for r in records}
        check(len(records) == len(results) == 2002, 'Missing or duplicate mutant')
        return results

    old, new = mutants('first'), mutants('timers')
    check(old.keys() == new.keys(), 'Mutant sets differ')
    transitions = Counter((old[h], new[h]) for h in old)
    check(transitions == {('killed', 'killed'): 1455, ('survived', 'killed'): 218,
                          ('survived', 'survived'): 329}, 'Unexpected mutation outcome')
    print(f'{len(new):,} matched variants, {list(new.values()).count("killed"):,} killed, '
          f'{transitions["survived", "killed"]} additional detections, {list(new.values()).count("survived")} survivors')


if __name__ == '__main__':
    verify_manifest(ROOT / 'reports/design.sha256')
    verify_manifest(REPORT / 'evidence.sha256')
    decode(REPORT / 'concurrent.csv')
    recount()
