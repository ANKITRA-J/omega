"""Reproduce the staged Omega layout through global routing, extracted timing or final checks."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

CORNERS=['nom_slow_1p08V_125C','nom_typ_1p20V_25C','nom_fast_1p32V_m40C']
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
    config='src/config_probe.json'
    if only and only.startswith('Project.'):
        # Keep each experimental step out of the default Classic flow.
        merged=json.loads(Path(config).read_text())
        merged['meta']['substituting_steps']['+OpenROAD.RepairAntennasPostGRT']=only
        config='src/config_staged.json'
        Path(config).write_text(json.dumps(merged,indent=2))
    cmd+=[config]
    print(f'Running {name}, log in {dest}.log',flush=True)
    with (base/(name+'.log')).open('x') as log:
        subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,check=True)
    return sorted(dest.glob('[0-9]*-*/state_out.json'))[-1]

def measure(base,name,state):
    violations=0
    for corner in CORNERS:
        result=step(base,name+'-'+corner,prev=state,only='OpenROAD.STAMidPNR',
                    overrides={'PNR_CORNERS':corner})
        m=json.loads(result.with_name('or_metrics_out.json').read_text())
        for key in ('design__max_fanout_violation','design__max_cap_violation',
                    'design__max_slew_violation','timing__hold_vio','timing__setup_vio'):
            violations+=m[f'{key}__count__corner:{corner}']
        print(corner, {k.split('__corner')[0]:v for k,v in m.items()
              if '__ws__corner' in k or 'vio__count__corner' in k or 'violation__count__corner' in k})

    return violations

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('output',type=Path,help='New run directory, outside any existing runs')
    p.add_argument('--through',choices=('global','timing','finish'),default='global')
    p.add_argument('--threads',type=int,default=8)
    p.add_argument('--load-trial',type=Path,metavar='STATE',
                   help='Start the separate load experiment at a repaired global state_out.json')
    p.add_argument('--snapshots',action='store_true',
                   help='Keep a debug ODB after each detailed-routing iteration')
    a=p.parse_args()
    base=a.output.resolve()
    if any(' ' in x for x in [str(ROOT),str(base),os.environ['PDK_ROOT']]):
        sys.exit('Physical tools need paths without spaces')
    os.chdir(ROOT)
    base.mkdir(parents=True,exist_ok=False)
    subprocess.run([sys.executable,'tt/tt_tool.py','--pdk','ihp-sg13cmos5l',
                    '--check-docs','--create-user-config'],check=True)
    merged=json.loads(Path('src/config.json').read_text())
    # The normal flow embeds all repairs in one composite. This diagnostic
    # script invokes them individually to make each corner measurable.
    steps=merged['meta']['substituting_steps']
    if steps.pop('+OpenROAD.RepairAntennasPostGRT')!='Project.OptimizeOmega':
        sys.exit('Unexpected repair sequence in src/config.json')
    merged.update(json.loads(Path('src/user_config.json').read_text()))
    Path('src/config_probe.json').write_text(json.dumps(merged,indent=2))
    if a.load_trial:
        # Run in a separate process so the experimental RC model never
        # reaches extraction, STA, or the default Classic build.
        state=a.load_trial.resolve(strict=True)
        overrides={'MAX_FANOUT_CONSTRAINT':8,'OPENROAD_THREADS':a.threads}
        for phase,ident in [('loads','LoadTrial'),('drivers','SRAMDrivers'),
                            ('adjust','Adjust'),('compact','Compact')]:
            state=step(base,phase,prev=state,only='Project.'+ident,overrides=overrides)
        check=step(base,'estimate',prev=state,only='Project.CheckLoads',overrides=overrides)
        metrics=json.loads(check.with_name('or_metrics_out.json').read_text())
        count=sum(metrics[k] for k in ('design__violations','antenna__violating__nets',
                                      'antenna__violating__pins'))
        for name in ('electrical','timing'):
            violations=(check.parent/(name+'.rpt')).read_text().count('VIOLATED')
            print(name,'violations',violations)
            count+=violations
        for name in ('setup','hold'):
            slacks=[line for line in (check.parent/(name+'.rpt')).read_text().splitlines()
                    if 'slack (' in line]
            if len(slacks)!=1 or '(MET)' not in slacks[0]:
                sys.exit('Review the calibrated '+name+' path')
            print(name,slacks[0].strip())
        if count:
            sys.exit('Review trial placement, timing, electrical and antenna failures')
        print('Estimates only. Verify antenna, routing and extracted timing.')
        if a.through!='global':
            postroute(base,state,a)
        return
    # Standard floorplan, placement and global route with the SRAM plugin.
    initial=step(base,'base',last='OpenROAD.RepairAntennasPostGRT')
    measure(base,'grt',initial)
    margin=step(base,'margin',prev=initial,only='OpenROAD.ResizerTimingPostGRT',
        overrides={'RUN_POST_GRT_RESIZER_TIMING':'true',
                   'GRT_RESIZER_SETUP_BUFFER_REMOVAL':'false',
                   'GRT_RESIZER_SETUP_SLACK_MARGIN':0.85,'GRT_RESIZER_HOLD_SLACK_MARGIN':0.135})
    measure(base,'mt',margin)
    elect=step(base,'elect',prev=margin,first='OpenROAD.RepairDesignPostGRT',
        last='OpenROAD.RepairAntennasPostGRT',overrides={'MAX_FANOUT_CONSTRAINT':8,
        'GRT_DESIGN_REPAIR_MAX_SLEW_PCT':15,'GRT_DESIGN_REPAIR_MAX_CAP_PCT':12})
    measure(base,'checked',elect)
    eco=step(base,'eco',prev=elect,only='Project.Closure',overrides={'MAX_FANOUT_CONSTRAINT':8})
    clean=step(base,'cleaneco',prev=eco,only='OpenROAD.RepairAntennasPostGRT')
    measure(base,'ecofinal',clean)
    final=step(base,'inc',prev=clean,only='Project.Incremental',overrides={'MAX_FANOUT_CONSTRAINT':8})
    count=measure(base,'incsta',final)
    antenna=step(base,'verify',prev=final,only='OpenROAD.CheckAntennas')
    metrics=json.loads(antenna.with_name('or_metrics_out.json').read_text())
    if count or metrics['antenna__violating__nets'] or metrics['antenna__violating__pins']:
        sys.exit('Review timing, electrical and antenna failures before routing')
    if a.through=='global':
        print('Global timing and antenna estimates passed. Detailed routing was not requested.')
        return
    postroute(base,final,a)


def postroute(base,final,a):
    routed=step(base,'candidate',prev=final,first='OpenROAD.DetailedRouting',
        last='OpenROAD.STAPostPNR',overrides={'OPENROAD_THREADS':a.threads,'DRT_SAVE_DRC_REPORT_ITERS':1 if a.snapshots else 5,
              'DRT_SAVE_SNAPSHOTS':'true' if a.snapshots else 'false'})
    if a.through=='finish':
        step(base,'finish',prev=routed,first='OpenROAD.IRDropReport',
             overrides={'OPENROAD_THREADS':a.threads})

if __name__=='__main__':
    main()
