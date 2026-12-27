"""Read local Omega run logs without starting, stopping or modifying a build."""
import argparse
import csv
import json
from datetime import datetime
from pathlib import Path
import re
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]


def log_writers(path):
    """Best-effort live indicator. Only look at processes holding this log open."""
    try:
        probe = subprocess.run(['lsof', '-Fpa', '--', str(path.resolve())],
                               capture_output=True, text=True, timeout=3)
    except (OSError, subprocess.TimeoutExpired):
        return []
    pid = None
    writers = set()
    for field in probe.stdout.splitlines():
        if field.startswith('p'):
            pid = field[1:]
        if pid and field in ('aw', 'au'):
            writers.add(pid)
    return sorted(writers)


def routing_progress(data):
    matches = list(re.finditer(r'\[INFO DRT-0195\] Start (\d+)(?:st|nd|rd|th) (.+?) iteration', data))
    if not matches:
        return None
    event = matches[-1]
    section = data[event.end():]
    if 'DRT-0199' in section or 'Flow complete.' in section:
        return None
    updates = re.findall(r'Completing (\d+)% with (\d+) violations', section)
    step = f'Routing pass {event[1]} ({event[2]})'
    if not updates:
        return step+' started'
    percent, count = updates[-1]
    return f'{step}    {percent}% of this pass    {int(count):,} provisional markers'


def status(folder, limit=None):
    print('Interval Omega    '+datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
    print('An open log shows a connected process. Routing progress updates in batches.')
    logs = sorted((p for p in folder.glob('*.log') if p.is_file()),
                  key=lambda p: p.stat().st_mtime, reverse=True)
    for path in logs[:limit]:
        stat = path.stat()
        data = path.read_text(errors='replace')
        lines = [x.strip() for x in data.splitlines() if x.strip()]
        print('\n'+path.name+'    '+datetime.fromtimestamp(stat.st_mtime).strftime('%m-%d %H:%M:%S'))
        if path == logs[0] or (path.is_symlink() and routing_progress(data)):
            writers = log_writers(path)
            age = max(0, int(time.time() - stat.st_mtime))
            detail = 'Log open for writing by PID '+', '.join(writers) if writers else 'No live writer confirmed'
            print(f'  {detail}    Latest message {age // 60}m {age % 60}s ago')
            progress = routing_progress(data)
            if progress:
                print('  '+progress)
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
        print('\nHistorical load trial estimate before detailed routing')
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
