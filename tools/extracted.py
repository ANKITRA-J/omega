"""Collect clock, delay and electrical results from actual RCX / STA runs."""
import argparse
import csv
import json
from pathlib import Path
import re

from physical import CORNERS, ROOT


def read_run(name, run):
    sta, = run.glob('*-openroad-stapostpnr')
    rcx, = run.glob('*-openroad-rcx')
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('runs', nargs='+', help='Label and LibreLane directory, e.g. routed=runs/full/candidate')
    parser.add_argument('--output', type=Path, default=ROOT/'reports/extracted.csv')
    args = parser.parse_args()
    rows = []
    for item in args.runs:
        name, path = item.split('=', 1)
        rows.extend(read_run(name, Path(path)))
    with args.output.open('w', newline='') as f:
        writer = csv.writer(f, lineterminator='\n')
        writer.writerow(['stage','period_ns','corner','setup_ns','hold_ns','bad_setup',
                         'bad_hold','slew','fanout','cap'])
        writer.writerows(rows)
    print(args.output.read_text(),end='')


if __name__ == '__main__':
    main()
