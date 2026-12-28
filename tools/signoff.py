"""Run independent checks on a single filled Omega layout and its extracted timing."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys
from xml.etree import ElementTree as ET

from direct_lvs import TOP
from extracted import read_run, require_clean
from physical import CORNERS, PDK, ROOT


def state(step, which='out'):
    return json.loads((step/f'state_{which}.json').read_text())


def provenance(run, streams):
    rows = read_run('filled', run)
    require_clean(run, rows)
    sta, = run.glob('*-openroad-stapostpnr')
    timing = state(sta)
    export, = streams.glob('*-klayout-streamout')
    lef, = streams.glob('*-magic-writelef')
    render, = streams.glob('*-klayout-render')
    paths = {key: Path(timing[key]).resolve(strict=True) for key in ('nl', 'pnl', 'def', 'odb')}
    for step in (export, lef, render):
        inputs = state(step, 'in')
        for key, path in paths.items():
            if Path(inputs[key]).resolve(strict=True) != path:
                raise ValueError(f'{step.name} uses another {key} checkpoint')
    paths['gds'] = Path(state(export)['gds']).resolve(strict=True)
    paths['lef'] = Path(state(lef)['lef']).resolve(strict=True)
    if paths['gds'].parent != export or paths['lef'].parent != lef:
        raise ValueError('Missing fresh layout export or LEF')
    if Path(state(render, 'in')['gds']).resolve(strict=True) != paths['gds']:
        raise ValueError('Render uses another GDS')
    paths['png'], = render.glob('*.png')
    paths['info'] = (ROOT/'info.yaml').resolve(strict=True)
    paths.update({c: Path(timing['sdf'][c]).resolve(strict=True) for c in CORNERS})
    paths.update({'spef_'+c: Path(v).resolve(strict=True) for c, v in timing['spef'].items()})
    return paths, rows


def hashes(files):
    return {name: sha256(path.read_bytes()).hexdigest() for name, path in files.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run', type=Path, help='Classic directory through STAPostPNR')
    parser.add_argument('output', type=Path, help='New directory for the verification records')
    parser.add_argument('--streams', type=Path, help='Separate export resumed from this same STA state')
    args = parser.parse_args()
    run = args.run.resolve()
    out = args.output.resolve()
    if ' ' in str(out):
        parser.error('Use an output directory without spaces')
    paths, rows = provenance(run, (args.streams or run).resolve())
    out.mkdir(parents=True, exist_ok=False)
    controls = ROOT/'reports/sram-controls.json'
    results = {'inputs_sha256': hashes(paths), 'extracted': rows, 'checks': {}}

    def record():
        (out/'checks.json').write_text(json.dumps(results, indent=2)+'\n')

    def run_check(label, script, *arguments, cwd=ROOT):
        with (out/(label+'.log')).open('x') as log:
            proc = subprocess.run([sys.executable, script, *arguments], cwd=cwd,
                                  stdout=log, stderr=subprocess.STDOUT)
        return proc.returncode == 0

    def finish(label, passed):
        results['checks'][label] = 'PASS' if passed else 'FAIL'
        record()
        return passed

    def execute(label, *args, **kwargs):
        print('Checking', label, flush=True)
        return finish(label, run_check(label, *args, **kwargs))

    record()
    tt = out/'tt'
    shutil.copytree(ROOT/'tt/precheck', tt/'precheck', ignore=shutil.ignore_patterns('reports'))
    (tt/'tech').symlink_to((ROOT/'tt/tech').resolve(strict=True), target_is_directory=True)
    (tt/'precheck/reports').mkdir()
    # Precheck searches for info.yaml starting in the layout directory.
    inputs = {'info': tt/'info.yaml', 'gds': tt/(TOP+'.gds'),
              'lef': tt/(TOP+'.lef'), 'pnl': tt/(TOP+'.v')}
    for key, target in inputs.items():
        shutil.copyfile(paths[key], target)
    # Each delay simulation writes only inside its own directory. Keep all
    # updates to the verification record in the main thread.
    with ThreadPoolExecutor(max_workers=len(CORNERS)) as pool:
        print('Checking delays for', ', '.join(CORNERS), flush=True)
        timed = {corner: pool.submit(run_check, corner, 'tools/timed.py', paths['nl'],
                                     paths[corner], '--output', out/corner)
                 for corner in CORNERS}
        execute('precheck', 'precheck.py', '--gds', tt/(TOP+'.gds'), '--tech', PDK, cwd=tt/'precheck')
        if hashes(inputs) != {k: results['inputs_sha256'][k] for k in inputs}:
            sys.exit('Staged precheck inputs differ from the signed checkpoint')
        report = tt/'precheck/reports/results.xml'
        cases = list(ET.parse(report).iter('testcase')) if report.exists() else []
        results['precheck_passed'] = [c.get('name') for c in cases if not any(
            child.tag in ('error', 'failure', 'skipped') for child in c)]
        if len(cases) != 10 or len(set(results['precheck_passed'])) != 10:
            results['checks']['precheck'] = 'FAIL'
        execute('metal', 'tools/check_metal.py', paths['gds'], paths['def'])
        full = execute('full_lvs', 'tools/direct_lvs.py', paths['gds'], paths['odb'], out/'lvs')
        db = out/'lvs/compare'/(TOP+'.lvsdb')
        if not full and controls.exists():
            results['sram_controls'] = json.loads(controls.read_text())
        execute('boundary_lvs', 'tools/boundary_lvs.py', db, '--negative-control')
        for corner, job in timed.items():
            finish(corner, job.result())
    if hashes(paths) != results['inputs_sha256']:
        sys.exit('Checkpoint changed while checks ran')
    record()
    print(json.dumps(results['checks'], indent=2))
    if any(v != 'PASS' for k, v in results['checks'].items() if k != 'full_lvs'):
        sys.exit('One or more layout or delay checks failed')
    shutil.copyfile(paths['png'], out/'final-layout.png')
    if not full:
        sys.exit('Full device LVS failed. Inspect the mismatch and the independent SRAM controls.')


if __name__ == '__main__':
    main()
