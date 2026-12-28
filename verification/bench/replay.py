"""Recheck the SPI target via Icarus RTL and optionally the frozen three-corner SDF."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import os
import re
import sys
import subprocess

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'tools'))
from omega import program, pin, image
from timed import split_sdf, instrument

TOP='tt_um_ankitraj_interval'
ARCHIVE=ROOT/'build/physical/final'
CORNERS=('nom_slow_1p08V_125C','nom_typ_1p20V_25C','nom_fast_1p32V_m40C')
GOLD=json.loads((ROOT/'reports/final-checks.json').read_text())['inputs_sha256']


def check(path,key):
    digest=sha256(path.read_bytes()).hexdigest()
    if digest!=GOLD[key]:
        raise ValueError(f'Digest mismatch for {key}')
    print(f'{key} {digest}',flush=True)


def run(corner,pilot=False,out=None):
    base=out or ROOT/'build/competition'/('pilot' if pilot else 'replay')
    work=base/corner
    work.mkdir(parents=True,exist_ok=True)
    frames=image({0:program('spi_target')},[(0,2,pin(0,'pp'))])
    (work/'boot.hex').write_text(''.join(f'{word:012x}\n' for word in frames))
    cmd=['iverilog','-g2012','-DSIM','-DFUNCTIONAL',f'-DBOOT_SIZE={len(frames)}',
         '-s','spi_tb','-o','run.vvp']
    if pilot:
        cmd.append('-DPILOT')
    if corner=='rtl':
        cmd+=['-I',ROOT/'src',*sorted((ROOT/'src').glob('*.v'))]
    else:
        sdf=ARCHIVE/'sdf'/corner/f'{TOP}__{corner}.sdf'
        nl=ARCHIVE/'nl'/f'{TOP}.nl.v'
        check(sdf,corner)
        cells,wires,ram=split_sdf(sdf.read_text())
        (work/'cells.sdf').write_text(cells)
        (work/'timed.v').write_text(instrument(nl.read_text(),wires,ram))
        lib=Path(os.environ['PDK_ROOT']).resolve()/'ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/verilog'
        cmd+=['-gspecify','-Ttyp','-DTIMED',lib/'sg13cmos5l_udp.v',lib/'sg13cmos5l_stdcell.v','timed.v']
    cmd.extend(sorted((ROOT/'test/sram_model').glob('*.v')))
    cmd.append(ROOT/'verification/bench/spi_tb.v')
    with (work/'compile.log').open('w') as out:
        subprocess.run(cmd,cwd=work,check=True,stdout=out,stderr=subprocess.STDOUT)
    result=subprocess.run(['vvp','-N','run.vvp'],cwd=work,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    (work/'sim.log').write_text(result.stdout)
    print(f'{corner} {result.stdout[:450]}',flush=True)
    if result.returncode or 'PASS SPI target' not in result.stdout or re.search('error|warning|fatal',result.stdout,re.I):
        sys.exit(f'Replay failure at {corner}')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--timed',action='store_true')
    parser.add_argument('--pilot',action='store_true',help='Shorter separate eight-frame run')
    parser.add_argument('--corners',choices=CORNERS,nargs='+',default=CORNERS)
    parser.add_argument('--output',type=Path,help='Fresh output directory, useful for retries')
    opts=parser.parse_args()
    if len(set(opts.corners))!=len(opts.corners):
        parser.error('select each corner once')
    if opts.output:
        opts.output.mkdir(parents=True,exist_ok=False)
    run('rtl',opts.pilot,opts.output)
    if opts.timed:
        check(ARCHIVE/'gds'/f'{TOP}.gds','gds')
        check(ARCHIVE/'nl'/f'{TOP}.nl.v','nl')
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(3) as executor:
            list(executor.map(lambda name: run(name,opts.pilot,opts.output),opts.corners))
