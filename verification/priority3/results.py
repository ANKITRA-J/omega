"""Reconcile simulated outcomes with explicit proof certificates by exact source hash."""
from collections import Counter, defaultdict
from pathlib import Path
import csv
import sys

from recheck import ARCHIVE, index

HERE = Path(__file__).resolve().parent
PUBLISHED = HERE.parents[1] / 'reports/competition/priority3'
MODULES = ('engine', 'guard', 'fabric', 'codec', 'host')
CATEGORIES = ('killed','survived','equivalent','invalid','timeout','runtime_error')


def rows(path):
    with path.open() as stream:
        return list(csv.DictReader(stream))


def summary(folder):
    original = index(ARCHIVE)
    proofs = {}
    for name in ('equivalence','module-equivalence'):
        for p in rows(folder/f'{name}.csv'):
            key = p['sha256']
            if p['result']!='PASS' or key in proofs:
                raise ValueError(f'Failed or duplicate proof: {key}')
            proofs[key] = p['relation']
    total = Counter()
    signals = defaultdict(Counter)
    seen = set()
    print('module variants', *CATEGORIES)
    for module in MODULES:
        counts = Counter()
        data = rows(folder/f'{module}.csv')
        for row in data:
            key = row['sha256']
            if key in seen or row['module']!=module or len(key)!=64:
                raise ValueError(f'Wrong or duplicate variant: {key}')
            seen.add(key)
            status = row['status']
            if status not in CATEGORIES or status=='equivalent':
                raise ValueError('Expected raw simulator classification')
            if key in proofs:
                relation = proofs.pop(key)
                expected = ('shared-state','prime-recode') if module=='engine' else (module,)
                if status!='survived' or relation not in expected:
                    raise ValueError(f'Inapplicable proof: {key}')
                status = 'equivalent'
            if module=='engine':
                old = original.pop(key)
                if row['prior']!=old['status']:
                    raise ValueError(f'Baseline mismatch: {key}')
                if old['status']=='killed':
                    if (status!='killed' or row['test']!='oracle81'
                            or old['cycle_or_error']!=row['cycle']):
                        raise ValueError(f'Lost prior detection: {key}')
                else:
                    signals[row['signal']][status] += 1
            counts[status] += 1
        print(module,len(data),*(counts[c] for c in CATEGORIES))
        total.update(counts)
    if proofs or original:
        raise ValueError('Unmatched proofs or missing engine mutations')
    print('total',len(seen),*(total[c] for c in CATEGORIES))
    print('prior-survivor-cluster variants',*CATEGORIES)
    for name, group in sorted(signals.items(), key=lambda x: (-sum(x[1].values()), x[0])):
        print(name, sum(group.values()), *(group[c] for c in CATEGORIES))


if __name__=='__main__':
    summary(Path(sys.argv[1]) if len(sys.argv)>1 else PUBLISHED)
