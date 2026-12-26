"""Compare global estimated and extracted SPEF loads on nets with identical names."""
import argparse
import csv
from pathlib import Path
import re
import sys


def loads(path):
    data = path.read_text()
    if '*C_UNIT 1 PF' not in data or '*DESIGN "tt_um_ankitraj_interval"' not in data:
        raise ValueError('Expected Omega SPEF in pF')
    names = dict(re.findall(r'^\*(\d+) (\S+)$',data,re.M))
    result = {}
    for name, cap in re.findall(r'^\*D_NET (\S+) (\S+)',data,re.M):
        if name.startswith('*'):
            name = names[name[1:]]
        if name in result:
            raise ValueError('Duplicate net '+name)
        result[name] = float(cap)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('estimated',type=Path)
    parser.add_argument('extracted',type=Path)
    args = parser.parse_args()
    est, actual = loads(args.estimated), loads(args.extracted)
    common = est.keys() & actual.keys()
    writer = csv.writer(sys.stdout, lineterminator='\n')
    writer.writerow(['min_estimate_pF','matched_nets','p05','p25','p50','p75','p90','p95','p99'])
    for threshold in (0.005,0.02,0.05,0.1):
        ratios = sorted(actual[n]/est[n] for n in common if est[n] >= threshold)
        if not ratios:
            raise ValueError('No matching nets above threshold')
        writer.writerow([threshold,len(ratios),*(round(ratios[int(q*len(ratios))],3)
                         for q in (0.05,0.25,0.5,0.75,0.9,0.95,0.99))])
