"""Compare outputs and next state at arbitrary shared state against the first Omega revision."""
import argparse
from pathlib import Path
import re
import subprocess
import tempfile

ROOT=Path(__file__).resolve().parents[1]
REFERENCE='7f2d7a6'
UNITS=[('guard','omega_guard'), ('fabric','omega_queue'), ('engine','omega_engine')]

def prepare(name,module,side):
    # memory_map converts small arrays to flip flops. Cut their Q/D pins.
    # A matching name means exactly the same state on both sides.
    return f"""
read_verilog -I. {name}.v
hierarchy -top {module}
proc
memory_map
opt_clean
expose -dff -evert-dff
rename {module} {side}
"""

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--reference',default=REFERENCE)
    args=parser.parse_args()
    def old(file):
        return subprocess.check_output(['git','show',args.reference+':src/'+file],cwd=ROOT,text=True)
    with tempfile.TemporaryDirectory(prefix='omega-eq-') as tmp:
        d=Path(tmp)
        (d/'isa.vh').write_text(old('isa.vh'))
        assert old('isa.vh')==(ROOT/'src/isa.vh').read_text()
        for file,module in UNITS:
            gold=old(file+'.v')
            new=(ROOT/'src'/(file+'.v')).read_text()
            if file=='engine':
                # The guard asserts this identity for all four lanes. Model that
                # interface locally so both modules have the same input ports.
                decl='input wire stop,input wire [3:0] veto,'
                assert new.count(decl)==1
                new=new.replace(decl,'input wire [3:0] veto,')
                new=new.replace('  reg [1:0] prime;', '  wire stop=|veto;\n  reg [1:0] prime;')
            (d/'old.v').write_text(gold)
            (d/'new.v').write_text(new)
            script=prepare('old',module,'ref')+'design -stash original\n'+prepare('new',module,'impl')+"""
design -copy-from original ref
miter -equiv -make_outcmp -flatten ref impl compare
hierarchy -top compare
opt -full
select -assert-none t:$dff* t:$mem*
stat
sat -verify -prove trigger 0 -show-inputs
"""
            (d/'run.ys').write_text(script)
            out=ROOT/'build'
            out.mkdir(exist_ok=True)
            log=out/('equiv-'+file+'.log')
            with log.open('w') as output:
                result=subprocess.run(['yosys','-s','run.ys'],cwd=d,stdout=output,stderr=subprocess.STDOUT)
            text=log.read_text()
            cuts=re.findall('New module port: '+module+r'/([^\n]+)\.d$',text,re.M)
            if result.returncode or 'no model found: SUCCESS' not in text or not cuts:
                raise SystemExit(f'Check {log}\n{text[-640:]}')
            print(f'{module} vs {args.reference} PASS, {len(set(cuts))} next-state vectors checked')

if __name__=='__main__':
    main()
