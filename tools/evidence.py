"""Build compact evidence from completed Omega simulations and layout checkpoints."""
import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path
from shutil import copyfile
from xml.etree import ElementTree as ET

ROOT=Path(__file__).resolve().parents[1]
REPORT=ROOT/'reports'
BUILD=ROOT/'build'
TRACES=['ports','audit','bridge','adaptive','burst']
CORNERS=['nom_slow_1p08V_125C','nom_typ_1p20V_25C','nom_fast_1p32V_m40C']

def write_csv(name,cols,rows):
    with (REPORT/name).open('w',newline='') as f:
        csv.writer(f,lineterminator='\n').writerows([cols,*rows])

def simulations(physical):
    labels={'icarus':'icarus','verilator':'verilator','gate':'gate','fpga_rtl':'fpga'}
    if physical:
        labels['global_gate']='global-gate'
    cases=None
    for name in labels.values():
        suite=ET.parse(BUILD/name/'results.xml')
        current=[t.get('name') for t in suite.iter('testcase')]
        if (len(set(current))!=13 or len(current)!=13 or
            any(list(suite.iter(problem)) for problem in ['failure','skipped','error']) or
            (cases and current!=cases)):
            raise SystemExit(f'Incomplete or failed test suite in {name}')
        cases=current
    rows=[]
    for trace in TRACES:
        file=trace+'.csv'
        hashes=[sha256((BUILD/name/file).read_bytes()).hexdigest() for name in labels.values()]
        if len(set(hashes))!=1 or not (BUILD/'icarus'/file).stat().st_size:
            raise SystemExit('Trace mismatch or missing data for '+trace)
        rows.append([file,*hashes])
    write_csv('simulation.csv',['test',*labels],[[c]+['pass']*len(labels) for c in cases])
    write_csv('parity.csv',['file',*labels],rows)
    for trace in TRACES[1:]:
        copyfile(BUILD/'icarus'/(trace+'.csv'),REPORT/(trace+'.csv'))

def layout(base):
    stages=['grt','mt','checked','ecofinal','incsta']
    rows=[]
    for stage in stages:
        for corner in CORNERS:
            step,=(base/(stage+'-'+corner)).glob('01-*/or_metrics_out.json')
            metrics=json.loads(step.read_text())
            period=json.loads(step.with_name('config.json').read_text())['CLOCK_PERIOD']
            keys=['timing__setup__ws','timing__hold__ws','timing__setup_vio__count',
                  'timing__hold_vio__count','design__max_slew_violation__count',
                  'design__max_fanout_violation__count','design__max_cap_violation__count']
            row=[metrics[k+'__corner:'+corner] for k in keys]
            rows.append([stage,period,corner[4:],*row])
            if stage=='incsta' and corner==CORNERS[0]:
                path=step.with_name('max.rpt').read_text().split('Startpoint:',2)
                first=path[0]+'Startpoint:'+path[1].split('slack (',1)[0]
                status=path[1].split('slack (',1)[1].splitlines()[0]
                (REPORT/'critical-path.rpt').write_text(first.lstrip()+'slack ('+status+'\n')
    write_csv('timing.csv',['stage','period_ns','corner','setup_ns','hold_ns','bad_setup',
                            'bad_hold','slew','fanout','cap'],rows)
    for pattern,out in [('inc/01-*/or_metrics_out.json','area.json'),
                        ('verify/01-*/or_metrics_out.json','antenna.json'),
                        ('base/*-yosys-synthesis/reports/stat.rpt','synthesis.rpt')]:
        src,=base.glob(pattern)
        text='\n'.join(line.rstrip() for line in src.read_text().splitlines())
        (REPORT/out).write_text(text.rstrip()+'\n')
    for pattern,out in [('base/*-openroad-globalrouting/openroad-globalrouting.log','global-route.rpt'),
                        ('eco/01-*/project-closure.log','repair-route.rpt')]:
        src,=base.glob(pattern)
        lines=src.read_text().splitlines()
        start=max(i for i,s in enumerate(lines) if '[INFO GRT-0096]' in s)
        (REPORT/out).write_text('\n'.join(s.rstrip() for s in lines[start:start+13])+'\n')

def board():
    data=json.loads((BUILD/'ulx3s-timing.json').read_text())
    used={k:v for k,v in data['utilization'].items() if v['used']}
    summary=dict(device='LFE5U-85F-6BG381',fmax_MHz=data['fmax'],resources=used,
                 bitstream_sha256=sha256((BUILD/'omega-ulx3s.bit').read_bytes()).hexdigest())
    (REPORT/'ulx3s.json').write_text(json.dumps(summary,indent=2)+'\n')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--runs',type=Path)
    p.add_argument('--simulation',action='store_true')
    p.add_argument('--global-gate',action='store_true')
    p.add_argument('--board',action='store_true')
    args=p.parse_args()
    if args.runs: layout(args.runs)
    if args.simulation or args.global_gate: simulations(args.global_gate)
    if args.board: board()
    if not any(vars(args).values()): p.error('Select an evidence source')
