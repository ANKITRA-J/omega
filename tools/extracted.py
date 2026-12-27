"""Collect clock, delay and electrical results from actual RCX / STA runs."""
import argparse
import csv
import json
from pathlib import Path
import re

from physical import CORNERS, ROOT


def read_run(name, run):
    sta = step(run, 'stapostpnr')
    rcx = step(run, 'rcx')
    state = json.loads((sta/'state_out.json').read_text())
    metrics = state['metrics']
    config = json.loads((sta/'config.json').read_text())
    period = float(config['CLOCK_PERIOD'])
    if not state['spef'] or not all(rcx.resolve() in Path(p).resolve(strict=True).parents
                                    for p in state['spef'].values()):
        raise ValueError(f'{name} has missing or stale SPEF')
    keys = ['timing__setup__ws','timing__hold__ws','timing__setup_vio__count',
            'timing__hold_vio__count','design__max_slew_violation__count',
            'design__max_fanout_violation__count','design__max_cap_violation__count']
    rows = []
    for corner in CORNERS:
        folder = sta/corner
        if folder.resolve() not in Path(state['sdf'][corner]).resolve(strict=True).parents:
            raise ValueError(f'{name} has a stale SDF for {corner}')
        sdc = (folder/'resolved.sdc').read_text()
        clock = re.search(r'create_clock -name clk -period ([.\d]+)', sdc)
        if not clock or float(clock[1]) != period or 'set_propagated_clock' not in sdc:
            raise ValueError('Check clock in '+str(folder))
        row = [metrics[k+'__corner:'+corner] for k in keys]
        rows.append([name,period,corner[4:],round(row[0],6),round(row[1],6),*row[2:]])
    return rows


def step(run, pattern):
    matches = list(run.glob('*-openroad-'+pattern))
    if len(matches) != 1:
        raise ValueError(f'Expected one {pattern} step in {run}, found {len(matches)}')
    return matches[0]


def require_clean(run, rows):
    """Reject incomplete, stale, or violating runs before starting layout sign-off."""
    sta = step(run, 'stapostpnr')
    fill = step(run, 'fillinsertion')
    route = step(run, 'detailedrouting')
    checks = [p for p in run.glob('*-openroad-checkantennas*') if route.name < p.name < fill.name]
    if len(checks) != 1:
        raise ValueError('No unique post-route antenna check in '+str(run))
    antenna = json.loads((checks[0]/'or_metrics_out.json').read_text())
    state = json.loads((sta/'state_out.json').read_text())
    filled = json.loads((fill/'state_out.json').read_text())
    for key in ('odb', 'nl', 'pnl', 'def'):
        view = Path(state[key]).resolve(strict=True)
        if view.parent != fill.resolve() or view != Path(filled[key]).resolve(strict=True):
            raise ValueError('Post-route timing is not based on the filled '+key)
    if not state['metrics']['design__instance__count__class:fill_cell']:
        raise ValueError('No filler cells')
    if [r[2] for r in rows] != [name[4:] for name in CORNERS]:
        raise ValueError('Unexpected timing corners')
    if state['metrics']['route__drc_errors'] != 0 or any(
            antenna['antenna__violating__'+k] != 0 for k in ('nets', 'pins')):
        raise ValueError('Router or antenna violations')
    if len(rows) != 3 or any(r[1] > 16.666 or r[3] < 0 or r[4] < 0 or any(r[5:]) for r in rows):
        raise ValueError('Clock, timing, or electrical requirements failed in '+str(run))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('runs', nargs='+', help='Label and LibreLane directory, e.g. routed=runs/full/physical')
    parser.add_argument('--output', type=Path, default=ROOT/'reports/extracted.csv')
    parser.add_argument('--require-clean', action='store_true',
                        help='Fail for clock, timing, electrical, router, antenna or filler issues')
    args = parser.parse_args()
    checks = []
    rows = []
    for item in args.runs:
        name, path = item.split('=', 1)
        result = read_run(name, Path(path))
        rows.extend(result)
        checks.append((Path(path), result))
    with args.output.open('w', newline='') as f:
        writer = csv.writer(f, lineterminator='\n')
        writer.writerow(['stage','period_ns','corner','setup_ns','hold_ns','bad_setup',
                         'bad_hold','slew','fanout','cap'])
        writer.writerows(rows)
    print(args.output.read_text(),end='')
    if args.require_clean:
        for run, result in checks:
            require_clean(run, result)


if __name__ == '__main__':
    main()
