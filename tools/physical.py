"""Run the native LibreLane Classic pipeline on Omega in a fresh directory."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

CORNERS = ['nom_slow_1p08V_125C', 'nom_typ_1p20V_25C', 'nom_fast_1p32V_m40C']
ROOT = Path(__file__).resolve().parents[1]
PDK = 'ihp-sg13cmos5l'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path, help='New directory for logs and physical results')
    parser.add_argument('--through', choices=('global', 'timing', 'finish'), default='timing')
    parser.add_argument('--strategy', choices=('DELAY 2', 'DELAY 4'))
    parser.add_argument('--threads', type=int, default=8)
    parser.add_argument('--snapshots', action='store_true',
                        help='Save a diagnostic routing database after each pass')
    a = parser.parse_args()
    out = a.output.resolve()
    pdk = Path(os.environ['PDK_ROOT']).resolve()
    if any(' ' in str(path) for path in (ROOT, out, pdk)):
        parser.error('Use checkout, output and PDK paths without spaces')
    if a.threads < 1:
        parser.error('Threads must be positive')
    os.chdir(ROOT)
    out.mkdir(parents=True, exist_ok=False)
    cfg = json.loads(Path('src/config.json').read_text())
    subprocess.run([sys.executable, 'tt/tt_tool.py', '--pdk', PDK,
                    '--check-docs', '--create-user-config'], check=True)
    cfg.update(json.loads(Path('src/user_config.json').read_text()))
    if cfg['CLOCK_PERIOD'] > 16.666:
        sys.exit('Clock target below 60 MHz')
    if a.strategy:
        cfg['SYNTH_STRATEGY'] = a.strategy
    if cfg['SYNTH_STRATEGY'] == 'DELAY 4':
        # The pad library contains output drivers ABC can mistake for core buffers.
        cfg['PAD_LIBS'] = {}
    merged = Path('src/config_merged.json')
    merged.write_text(json.dumps(cfg, indent=2))
    run = out/'physical'
    run.mkdir()
    cmd = [sys.executable, '-m', 'librelane', '--pdk', PDK, '--pdk-root', str(pdk),
           '--hide-progress-bar', '--run-tag', 'physical', '--force-run-dir', str(run),
           '-c', f'OPENROAD_THREADS={a.threads}']
    if a.through != 'finish':
        cmd += ['--to', 'OpenROAD.STAPostPNR' if a.through == 'timing' else
                'OpenROAD.ResizerTimingPostGRT']
    if a.snapshots:
        cmd += ['-c', 'DRT_SAVE_DRC_REPORT_ITERS=1', '-c', 'DRT_SAVE_SNAPSHOTS=true']
    print(cfg['SYNTH_STRATEGY'], cfg['CLOCK_PERIOD'], 'ns. Log in', out/'run.log', flush=True)
    with (out/'run.log').open('x') as log:
        subprocess.run(cmd+[str(merged)], check=True, stdout=log, stderr=subprocess.STDOUT)
    if a.through != 'global':
        subprocess.run([sys.executable, 'tools/extracted.py', 'candidate='+str(run),
                        '--output', str(out/'extracted.csv'), '--require-clean'], check=True)


if __name__ == '__main__':
    main()
