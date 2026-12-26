"""Read local Omega run logs without starting, stopping or modifying a build."""
import argparse
import csv
import json
from datetime import datetime
from pathlib import Path
import re
import sys
import time

ROOT = Path(__file__).resolve().parents[1]


def status(folder, limit=None):
    print('Interval Omega    '+datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
    print('Last recorded log lines. File times alone cannot confirm a running job.')
    logs = sorted((p for p in folder.glob('*.log') if p.is_file()),
                  key=lambda p: p.stat().st_mtime, reverse=True)
    for path in logs[:limit]:
        stat = path.stat()
        data = path.read_text(errors='replace')
        lines = [x.strip() for x in data.splitlines() if x.strip()]
        print('\n'+path.name+'    '+datetime.fromtimestamp(stat.st_mtime).strftime('%m-%d %H:%M:%S'))
        passes = re.findall(r'\[INFO DRT-0199\]\s+Number of violations = (\d+)', data)
        if passes:
            print('  Last completed routing passes   '+' → '.join(passes[-6:]))
        for line in lines[-2:]:
            print('  '+line[:108])
    if limit and len(logs) > limit:
        print('\nShowing the newest', limit, 'of', len(logs), 'logs. Use make status for all.')
    if not logs:
        print('No local logs in', folder)
    rows = ROOT/'reports/extracted.csv'
    if rows.is_file():
        print('\nRecorded extracted timing at 16.666 ns')
        print('  Stage                 Corner                  Setup ns    Hold ns    Setup failures')
        with rows.open() as f:
            for r in csv.DictReader(f):
                print(f"  {r['stage']:<21} {r['corner']:<22} {float(r['setup_ns']):9.3f} "
                      f"{float(r['hold_ns']):10.3f} {r['bad_setup']:>12}")
    trial = ROOT/'reports/load-trial.json'
    if trial.is_file():
        data = json.loads(trial.read_text())
        print('\nCalibrated global estimate before detailed routing')
        print(f"  Setup {data['setup_ns']:+.3f} ns    Hold {data['hold_ns']:+.3f} ns")
    print('\nFull logs in', folder)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--watch', action='store_true', help='Update every five seconds until Ctrl-C')
    parser.add_argument('--logs', type=Path, default=ROOT/'build/physical/logs')
    args = parser.parse_args()
    try:
        while True:
            if args.watch and sys.stdout.isatty():
                print('\033[2J\033[H', end='')
            status(args.logs, 4 if args.watch else None)
            if not args.watch:
                break
            print('Ctrl-C closes this viewer. It leaves the build alone.', flush=True)
            time.sleep(5)
    except KeyboardInterrupt:
        pass
