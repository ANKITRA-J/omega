"""Collect clock, delay and electrical results from actual RCX / STA runs."""
import argparse
import csv
import hashlib
import json
import math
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
        if not all(math.isfinite(x) for x in row):
            raise ValueError(f'Non-finite metric for {corner}: {row}')
        # Never round a marginal failure into a passing zero.
        slacks = [round(x, 6) or x for x in row[:2]]
        rows.append([name, period, corner[4:], *slacks, *row[2:]])
    return rows


def step(run, pattern):
    matches = list(run.glob('*-openroad-'+pattern))
    if len(matches) != 1:
        raise ValueError(f'Expected one {pattern} step in {run}, found {len(matches)}')
    return matches[0]


def require_same_view(run, key, reference, *states):
    """Accept byte-identical copies written by the ODB reporting steps."""
    base = Path(reference[key]).resolve(strict=True)
    files = {Path(s[key]).resolve(strict=True) for s in states} | {base}
    if any(run.resolve() not in f.parents or not f.stat().st_size for f in files):
        raise ValueError('Missing or out-of-run '+key)
    if len(files) > 1:
        hashes = set()
        for f in files:
            with f.open('rb') as stream:
                hashes.add(hashlib.file_digest(stream, 'sha256').digest())
        if len(hashes) != 1:
            raise ValueError('Different checkpoints for '+key)


def require_clean(run, rows):
    """Reject incomplete, stale, or violating runs before starting layout sign-off."""
    sta = step(run, 'stapostpnr')
    fill = step(run, 'fillinsertion')
    rcx = step(run, 'rcx')
    repair = step(run, 'repairantennaspostdrt')
    checks = [p for p in run.glob('*-openroad-checkantennas*') if repair.name < p.name < fill.name]
    if len(checks) != 1:
        raise ValueError('No unique post-route antenna check in '+str(run))

    def views(directory, which='out'):
        return json.loads((directory/f'state_{which}.json').read_text())

    # A resumed flow may have finished DetailedRouting in another run.
    # Follow its recorded database instead of looking for a sibling step.
    before = views(repair, 'in')
    origin = Path(before['odb']).resolve(strict=True)
    if not origin.parent.name.endswith('-openroad-detailedrouting') or (
            Path(views(origin.parent)['odb']).resolve(strict=True) != origin):
        raise ValueError('Antenna repair lacks a completed detailed route')
    require_same_view(run, 'odb', views(repair), views(checks[0], 'in'), views(fill, 'in'))
    antenna = json.loads((checks[0]/'or_metrics_out.json').read_text())
    state, filled = views(sta), views(fill)
    rcx_input, sta_input = views(rcx, 'in'), views(sta, 'in')
    if views(rcx)['spef'] != sta_input['spef'] or sta_input['spef'] != state['spef']:
        raise ValueError('Timing and extraction use different SPEF files')
    for key in ('odb', 'nl', 'pnl', 'def'):
        if Path(filled[key]).resolve(strict=True).parent != fill.resolve():
            raise ValueError('Filler step did not generate a new '+key)
        require_same_view(run, key, filled, rcx_input, sta_input, state)
    if not state['metrics']['design__instance__count__class:fill_cell']:
        raise ValueError('No filler cells')
    if [r[2] for r in rows] != [name[4:] for name in CORNERS]:
        raise ValueError('Unexpected timing corners')
    for corner in CORNERS:
        # LibreLane 3.1.0's clock.rpt header assigns the propagated flag to
        # is_virtual. The separate report queries OpenSTA directly.
        if (sta/corner/'unpropagated.rpt').read_text().strip():
            raise ValueError('Unpropagated clock in '+corner)
        if state['metrics']['timing__unannotated_net_filtered__count__corner:'+corner] != 0:
            raise ValueError('Missing routed parasitics in '+corner)
    if state['metrics']['route__drc_errors'] != 0 or any(
            antenna['antenna__violating__'+k] != 0 for k in ('nets', 'pins')):
        raise ValueError('Router or antenna violations')
    if len(rows) != 3 or any(not 0 < r[1] <= 16.666 or r[3] < 0 or r[4] < 0 or any(r[5:]) for r in rows):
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
