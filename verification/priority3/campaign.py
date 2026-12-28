"""Deterministic mutation campaign on temporary HDL, with port-level scoreboards."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import csv
from hashlib import sha256
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from recheck import ROOT, ARCHIVE, index

HERE = Path(__file__).resolve().parent
FIELDS = ['module', 'line', 'offset', 'signal', 'bit', 'operator', 'replacement', 'sha256',
          'prior', 'status', 'test', 'cycle', 'reason']
sys.path.insert(0, str(ROOT / 'verification/bench'))
import mutations


def make_edit(module, original, site):
    first, last, signal, bit, op, edit = site
    source = original[:first] + edit + original[last:]
    row = dict(module=module, line=original.count('\n', 0, first)+1, offset=first,
               signal=signal, bit=bit, operator=op, replacement=edit,
               sha256=sha256(source.encode()).hexdigest())
    return row, source


def engine_cases(out):
    rerun = index(out / 'recheck.csv')
    if rerun != index(ARCHIVE):
        raise ValueError('Require exact reproduction of the archived engine set')
    for site in mutations.candidates():
        row, source = make_edit('engine', mutations.SOURCE, site)
        old = rerun.pop(row['sha256'])
        row['prior'] = old['status']
        if old['status'] == 'killed':
            row.update(status='killed', test='oracle81', cycle=old['cycle_or_error'])
        yield row, source
    if rerun:
        raise ValueError('Missing variants')


def execute(work, module, source, args=()):
    bench = 'engine_tb' if module=='engine' else 'vectors_tb'
    tb = HERE / f'{bench}.sv'
    with tempfile.TemporaryDirectory(dir=work) as tmp:
        dut = Path(tmp) / (module + '.v')
        dut.write_text(source)
        executable = Path(tmp) / 'sim'
        try:
            cmd = ['iverilog', '-g2012', '-I', ROOT/'src', '-D'+module.upper(), '-s', bench,
                   '-o', executable, dut, tb]
            r = subprocess.run(cmd, cwd=work, capture_output=True, timeout=15, text=True)
            if r.returncode:
                return dict(status='invalid', reason=r.stderr[:200])
            r = subprocess.run(['vvp', '-N', executable, *args], cwd=work,
                               capture_output=True, timeout=120, text=True)
        except subprocess.TimeoutExpired:
            return dict(status='timeout', reason='compile or simulation exceeded limit')
        # No kill credit for crashes, unrecognized output or a missing input fixture.
        event = re.findall(r'^(MATCH|MISMATCH) (?:(\S+) )?(\d+)$', r.stdout, re.M)
        if r.returncode or r.stderr or len(event) != 1:
            return dict(status='runtime_error', reason=(r.stderr + r.stdout)[:200])
        outcome, label, cycle = event[0]
        return dict(status='killed' if outcome == 'MISMATCH' else 'survived',
                    test=label or 'complete', cycle=cycle)


def run_module(out, module, workers):
    with tempfile.TemporaryDirectory(prefix='omega-priority3-') as base:
        work = Path(base)
        src = (ROOT / 'src' / (module+'.v')).read_text()
        if module == 'engine':
            cases = list(engine_cases(out))
        else:
            from modules import prepare, candidates
            prepare(module, work)
            cases = [make_edit(module, src, site) for site in candidates(module, src)]
        if len(cases) != len({row['sha256'] for row, _ in cases}):
            raise ValueError('Duplicate variant')
        print(f'{module}: {len(cases)} variants, source SHA-256 {sha256(src.encode()).hexdigest()}')
        with ThreadPoolExecutor(workers) as pool:
            def control(args):
                result = execute(work, module, src, args)
                if result['status'] != 'survived':
                    raise RuntimeError(f'Unmodified {module} {args} failed: {result}')
                return result['cycle']

            print('Control passed', control(()), 'clocks')
            # The long cases differ only in pause duration. Run each unmodified control
            # and the increment-mask variant whose first divergence is at that power.
            if module == 'engine':
                powers = range(11, 24)
                clocks = list(pool.map(control, [(f'+age_power={n}',) for n in powers]))
                print('Paused TICK controls passed for 2^11..2^23:', clocks)

            def test(case):
                row, source = case
                if 'status' in row:
                    return row
                row.update(execute(work, module, source))
                if (module == 'engine' and row['signal'] == 'age' and row['line'] == 127
                        and row['operator'] == '&' and row['status'] == 'survived'):
                    if row['bit'] not in powers:
                        raise ValueError(row)
                    row.update(execute(work, module, source, (f"+age_power={row['bit']}",)))
                return row

            stats = Counter()
            with (out / (module+'.csv')).open('x') as f:
                writer = csv.DictWriter(f, fieldnames=FIELDS, lineterminator='\n')
                writer.writeheader()
                for row in pool.map(test, cases):
                    stats[row['status']] += 1
                    writer.writerow(row)
        print(module, dict(stats), flush=True)
        if set(stats) - {'survived', 'killed'}:
            raise RuntimeError('Inspect incomplete runs')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('out', type=Path)
    p.add_argument('modules', choices=['engine','guard','fabric','codec','host'], nargs='+')
    p.add_argument('--workers', type=int, default=3)
    opts = p.parse_args()
    opts.out.mkdir(parents=True, exist_ok=True)
    for name in opts.modules:
        run_module(opts.out, name, opts.workers)
