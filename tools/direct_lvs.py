"""Run the SG13CMOS5L KLayout deck against the streamed GDS and powered CDL."""
import argparse
import os
from pathlib import Path
import re
import subprocess
import sys

TOP = 'tt_um_ankitraj_interval'
RAM = ['RM_IHPSG13_1P_'+s+'_c2_bm_bist' for s in ('256x16','512x32')]


def generate(odb, out, root):
    libs = root/'libs.ref'
    paths = [libs/'sg13cmos5l_stdcell/cdl/sg13cmos5l_stdcell.cdl']
    paths.extend(libs/'sg13cmos5l_sram/cdl'/(cell+'.cdl') for cell in RAM)
    circuits = {}
    for path in paths:
        # Normalize CDL bus delimiters to the pin names in the LEF.
        data = re.sub(r'<(\d+)>', r'[\1]', path.read_text())
        defs = re.findall(r'(^\.SUBCKT (\S+).*?^\.ENDS[^\n]*)', data, re.I|re.S|re.M)
        if not defs or len(defs) != len(re.findall(r'^\.SUBCKT ', data, re.I|re.M)):
            raise ValueError('Cannot parse '+str(path))
        for definition, name in defs:
            # Both macro files include common leaf definitions.
            if circuits.setdefault(name, definition) != definition:
                raise ValueError('Conflicting CDL definitions for '+name)
    masters = [body for name, body in circuits.items() if name in RAM or name.startswith('sg13cmos5l_')]
    (out/'masters.cdl').write_text('* Master pin order\n'+'\n'.join(masters)+'\n')
    (out/'write.tcl').write_text('read_db $::env(OMEGA_ODB)\n'
        'write_cdl -include_fillers -masters {masters.cdl} placed.cdl\n')
    with (out/'write.log').open('w') as log:
        subprocess.run(['openroad','-exit','-no_init','-no_splash','write.tcl'], check=True,
                       cwd=out, stdout=log, stderr=subprocess.STDOUT,
                       env={**os.environ,'OMEGA_ODB':str(odb.resolve())})
    if re.search(r'\[(WARNING|ERROR) ', (out/'write.log').read_text()):
        raise ValueError('Inspect CDL export in write.log')
    top = (out/'placed.cdl').read_text()
    if '.SUBCKT '+TOP+' ' not in top or any(top.count(' '+n+'\n') != c for n,c in zip(RAM,[4,1])):
        raise ValueError('Check top cell and SRAM instance names/counts')
    source = '* Powered Omega netlist and IHP masters\n'+'\n'.join(circuits.values())+'\n'+top
    (out/'reference.cdl').write_text(source)
    print('CDL instances', len(re.findall('^X', top, re.M)), flush=True)


def compare(root, out, cell, layout, cdl):
    cmd = [sys.executable, root/'libs.tech/klayout/tech/lvs/run_lvs.py',
           '--layout',layout,'--netlist',cdl,'--run_dir',out/'compare',
           '--run_mode','deep','--topcell',cell,'--top_lvl_pins']
    with (out/'lvs.log').open('w') as log:
        subprocess.run(cmd, cwd=out, stdout=log, stderr=subprocess.STDOUT, check=True)
    # The PDK driver can exit successfully even if the comparison fails.
    result = (out/'lvs.log').read_text()
    return bool(re.search(r'\| Status +\| PASS +\|', result)) and "Netlists don't match" not in result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--sram-controls', action='store_true',
                   help='Compare each unmodified vendor SRAM directly against its own CDL')
    p.add_argument('gds', type=Path, nargs='?')
    p.add_argument('odb', type=Path, nargs='?')
    p.add_argument('output', type=Path, help='New directory without spaces')
    a = p.parse_args()
    out = a.output.resolve()
    root = Path(os.environ['PDK_ROOT']).absolute()/'ihp-sg13cmos5l'
    if ' ' in str(out):
        sys.exit('Use a run directory without spaces')
    if a.sram_controls and (a.gds or a.odb):
        p.error('Only the output directory is used for SRAM controls')
    if not a.sram_controls and not (a.gds and a.odb):
        p.error('Supply both GDS and ODB')
    out.mkdir(parents=True, exist_ok=False)
    if a.sram_controls:
        source = root/'libs.ref/sg13cmos5l_sram'
        failed = []
        for cell in RAM:
            folder = out/cell
            folder.mkdir()
            passed = compare(root, folder, cell, source/'gds'/(cell+'.gds'), source/'cdl'/(cell+'.cdl'))
            print(cell, 'PASS' if passed else 'FAIL', flush=True)
            if not passed:
                failed.append(cell)
        if failed:
            sys.exit('LVS failed for '+', '.join(failed))
        return
    generate(a.odb, out, root)
    local = out/(TOP+'.gds')
    local.symlink_to(a.gds.resolve(strict=True))
    if not compare(root, out, TOP, local, out/'reference.cdl'):
        sys.exit('LVS did not pass. Review '+str(out/'lvs.log'))
    print('KLayout LVS passed with strict port matching')


if __name__ == '__main__':
    main()
