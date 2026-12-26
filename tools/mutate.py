"""Negative controls. Each change must fail the intended test for the right reason."""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
import xml.etree.ElementTree as ET

root=Path(__file__).resolve().parents[1]
experiments=[
    ('engine.v','dt}>>ir[2:0]','dt}>>0','bridge','interval relay'),
    ('guard.v','4\'d2 :','4\'d1 :','veto','AssertionError'),
    ('engine.v','delay_left<={6\'b0,ir[5:0]};','delay_left<={6\'b0,ir[5:0]}+1;','live_fault','AssertionError'),
    ('project.v','sync[7:4],sync[15:8]','sync[7:4],sync[15:9],drive[0]','burst','AssertionError'),
    ('host.v',"32'h04c11db7","32'h04c11db6",'boot','AssertionError')]
for filename,old,new,case,diagnostic in experiments:
    with tempfile.TemporaryDirectory(dir='/tmp',prefix='omega-mut-') as folder:
        dest=Path(folder)
        for d in ('src','tools','test','spec','firmware'):
            shutil.copytree(root/d,dest/d,ignore=shutil.ignore_patterns('__pycache__','sim_build','*.fst','*.xml','gate_level_netlist.v'))
        path=dest/'src'/filename
        text=path.read_text()
        assert old in text, old
        path.write_text(text.replace(old,new,1))
        r=subprocess.run([sys.executable,'tools/test_run.py','--filter',case],cwd=dest,
                         stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
        xml=dest/'build/icarus/results.xml'
        log=dest/'build/icarus/simulation.log'
        if (not r.returncode or not xml.exists() or not log.exists() or
            not any(c.get('name')==case and c.find('failure') is not None for c in ET.parse(xml).iter('testcase'))
            or diagnostic not in log.read_text() or 'AssertionError' not in log.read_text()):
            sys.exit(f'Invalid control or surviving mutation {filename} {case}\n{r.stdout[-900:]}')
        print(f'{filename} {case} mutation detected')

# Independently challenge both the instruction interpreter and the boundary
# checks. Reject build errors or timeouts as evidence of bug detection.
for before,after,name in [
    ('threshold<=arg;', 'threshold<=0;', 'branch threshold'),
    ('imm==8 && sp==0', 'imm==8 && sp<=1', 'valid return rejected'),
    ('period<=adapted;', 'period<=clipped;', 'slew limiter'),
    ('rx<=bank;', 'rx<=tx;', 'register readback')]:
    with tempfile.TemporaryDirectory(dir='/tmp',prefix='omega-isa-mut-') as folder:
        dest=Path(folder)
        for d in ('src','tools','spec','verification'):
            shutil.copytree(root/d,dest/d,ignore=shutil.ignore_patterns('__pycache__'))
        engine=dest/'src/engine.v'
        text=engine.read_text()
        if text.count(before)!=1:
            sys.exit('Mutation target changed: '+before)
        engine.write_text(text.replace(before,after))
        result=subprocess.run([sys.executable,'verification/reference.py'],cwd=dest,
                              stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
        if result.returncode==0 or 'expected ' not in result.stdout or 'received ' not in result.stdout:
            sys.exit('Invalid or missed mutation '+name+'\n'+result.stdout[-500:])
        print('reference model detected '+name+' mutation')
