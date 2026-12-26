"""Reproduce the staged placement and strict global-routing experiment in a fresh directory."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

CORNERS=['nom_slow_1p08V_125C','nom_typ_1p20V_25C','nom_fast_1p32V_m40C']
MC=' '.join([CORNERS[0],CORNERS[2],CORNERS[1]])
ROOT=Path(__file__).resolve().parents[1]

def step(base,name,*,prev=None,only=None,first=None,last=None,overrides=None):
    dest=base/name
    dest.mkdir()
    cmd=[sys.executable,'-m','librelane','--pdk','ihp-sg13cmos5l',
         '--pdk-root',os.environ['PDK_ROOT'],'--hide-progress-bar',
         '--run-tag',name,'--force-run-dir',str(dest)]
    if only: cmd+=['--only',only]
    if first: cmd+=['--from',first]
    if last: cmd+=['--to',last]
    if prev: cmd+=['-i',str(prev)]
    for key,value in (overrides or {}).items():
        cmd+=['-c',f'{key}={value}']
    cmd+=['src/config_merged.json']
    print(f'Running {name}, log in {dest}.log',flush=True)
    with (base/(name+'.log')).open('x') as log:
        subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,check=True)
    return sorted(dest.glob('[0-9]*-*/state_out.json'))[-1]

def measure(base,name,state,period=None):
    for corner in CORNERS:
        result=step(base,name+'-'+corner,prev=state,only='OpenROAD.STAMidPNR',
                    overrides={'PNR_CORNERS':corner, **({'CLOCK_PERIOD':period} if period else {})})
        m=json.loads(result.with_name('or_metrics_out.json').read_text())
        print(corner, {k.split('__corner')[0]:v for k,v in m.items()
              if '__ws__corner' in k or 'vio__count__corner' in k or 'violation__count__corner' in k})

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('output',type=Path,help='New run directory, outside any existing runs')
    a=p.parse_args()
    base=a.output.resolve()
    if any(' ' in x for x in [str(ROOT),str(base),os.environ['PDK_ROOT']]):
        sys.exit('Physical tools need paths without spaces')
    os.chdir(ROOT)
    base.mkdir(parents=True,exist_ok=False)
    subprocess.run([sys.executable,'tt/tt_tool.py','--pdk','ihp-sg13cmos5l',
                    '--check-docs','--create-user-config'],check=True)
    merged=json.loads(Path('src/config.json').read_text())
    merged.update(json.loads(Path('src/user_config.json').read_text()))
    Path('src/config_merged.json').write_text(json.dumps(merged,indent=2))
    # Pre-CTS placement uses the standard routing reserve. Do the extra
    # multi-corner repair only after the normal post-CTS resizer.
    original=step(base,'base',last='OpenROAD.ResizerTimingPostCTS')
    measure(base,'initial',original)
    repaired=step(base,'repair',prev=original,only='OpenROAD.ResizerTimingPostCTS',
        overrides={'PNR_CORNERS':MC,'PL_RESIZER_SETUP_SLACK_MARGIN':0.45,
                   'PL_RESIZER_HOLD_SLACK_MARGIN':0.12})
    measure(base,'repaired',repaired)
    route_opts={'GRT_ADJUSTMENT':0.12,'GRT_ALLOW_CONGESTION':'false','GRT_OVERFLOW_ITERS':25}
    route=step(base,'route',prev=repaired,only='OpenROAD.GlobalRouting',overrides=route_opts)
    measure(base,'global',route)
    fixed=step(base,'postfix',prev=route,first='OpenROAD.CheckAntennas',
               last='OpenROAD.ResizerTimingPostGRT',
               overrides={**route_opts,'PNR_CORNERS':MC,'GRT_RESIZER_SETUP_SLACK_MARGIN':0.22,
                          'GRT_RESIZER_HOLD_SLACK_MARGIN':0.12,'RUN_POST_GRT_RESIZER_TIMING':'true'})
    measure(base,'final-grt',fixed)
    step(base,'antenna',prev=fixed,only='OpenROAD.CheckAntennas')
    polished=step(base,'polish',prev=fixed,first='OpenROAD.RepairDesignPostGRT',
        last='OpenROAD.RepairAntennasPostGRT',overrides={**route_opts,'PNR_CORNERS':MC,
        'RUN_POST_GRT_DESIGN_REPAIR':'true','GRT_DESIGN_REPAIR_RUN_GRT':'true',
        'GRT_RESIZER_SETUP_SLACK_MARGIN':0.22,'GRT_RESIZER_HOLD_SLACK_MARGIN':0.12})
    measure(base,'polished',polished)
    step(base,'polished-antenna',prev=polished,only='OpenROAD.CheckAntennas')
    measure(base,'fallback',polished,17.857)
    print('Global estimates only. Review all violations before detailed routing.')
if __name__=='__main__':
    main()
