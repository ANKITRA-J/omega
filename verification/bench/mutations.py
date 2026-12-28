"""Single-site bit mutations in engine sequential assignments. No working-tree edits."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import csv
import hashlib
from pathlib import Path
from random import Random
import re
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'verification'))
from reference import cases, oracle, assemble, timer_cases
SOURCE=(ROOT/'src/engine.v').read_text()
WIDTHS={1:'running last_word hold adjusting', 2:'prime', 3:'sp kind', 4:'scale fault',
        5:'flags', 8:'pc fetch rx tx count threshold', 12:'delay_left divider',
        16:'dt waited period dt_min dt_max margin since_edge ir cached', 18:'sum', 24:'age'}
WIDTH={k:w for w,names in WIDTHS.items() for k in names.split()}


def candidates():
    body=SOURCE.index('always @(posedge clk)')
    for m in re.compile(r'\b(\w+)<=([^;]+);').finditer(SOURCE,body):
        name,rhs=m.groups()
        if name not in WIDTH:
            continue
        width=WIDTH[name]
        for bit in range(width):
            mask=1<<bit
            # Avoid obviously identical edits for known constant RHS values.
            for op,value in [('^',mask),('|',mask),('&', (1<<width)-1-mask)]:
                if op!='^' and re.fullmatch(r"[0-9]+('[dh][0-9a-f]+)?",rhs):
                    continue
                edit=f"({rhs}) {op} {width}'h{value:x}"
                yield (m.start(2),m.end(2),name,bit,op,edit)


def fixtures(folder, vectors):
    with (folder/'programs.txt').open('w') as f, (folder/'expect.txt').open('w') as g:
        cov=Counter()
        for source,cfg in vectors:
            code=assemble('\n'.join(source))
            fields=[len(code),*cfg,*code]
            fields[5]&=255
            print(' '.join(f'{v:x}' for v in fields),file=f)
            for state in oracle(source,*cfg,cov):
                print(f'{state:x}',file=g)
    # Stop at the first observable discrepancy against the independent model.
    tb=(ROOT/'verification/lane_tb.v').read_text()
    tb=tb.replace('integer f,g,i,n,c;', 'integer f,g,i,n,c,k=0; reg [159:0] wanted;')
    tb=tb.replace('"cycles.txt","w"', '"expect.txt","r"')
    tb=tb.replace('$fdisplay(g,"%h",{running', '''n=$fscanf(g,"%h",wanted);
                if(n!=1) $fatal(1,"short oracle");
                if(wanted !== {running''')
    tb=tb.replace('pop});','''pop}) begin
                    $display("MISMATCH %0d",k);
                    $finish;
                end
                k=k+1;''')
    tb=tb.replace('$fclose(f);', '''if($fscanf(g,"%h",wanted)==1) $fatal(1,"trailing oracle");
        $display("MATCH %0d",k);
        $fclose(f);''')
    (folder/'check.v').write_text(tb)


def run(folder, spec):
    first,last,signal,bit,op,edit=spec
    src=SOURCE[:first]+edit+SOURCE[last:]
    row=[SOURCE.count('\n',0,first)+1,first,signal,bit,op,edit,hashlib.sha256(src.encode()).hexdigest()]
    with tempfile.TemporaryDirectory(prefix='case-',dir=folder) as tmp:
        file=Path(tmp)/'mut.v'
        file.write_text(src)
        binary=Path(tmp)/'run.vvp'
        for cmd in (['iverilog','-g2012','-I',str(ROOT/'src'),'-s','lane_tb','-o',binary,file,'check.v'],
                    ['vvp',binary]):
            try:
                r=subprocess.run(cmd,cwd=folder,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                                 timeout=10,text=True)
            except subprocess.TimeoutExpired:
                return row+['timeout','']
            if r.returncode:
                return row+['invalid' if cmd[0]=='iverilog' else 'runtime_error',r.stdout[:120]]
        m=re.search(r'^(MISMATCH|MATCH) (\d+)$',r.stdout,re.M)
        if not m:
            return row+['invalid',r.stdout[:120]]
        return row+['killed' if m[1]=='MISMATCH' else 'survived',m[2]]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--count',type=int,default=1200)
    parser.add_argument('--workers',type=int,default=3)
    parser.add_argument('--random-cases',type=int,default=32)
    parser.add_argument('--timers',action='store_true')
    args=parser.parse_args()
    vectors=list(cases(args.random_cases))
    if args.timers:
        vectors.extend(timer_cases())
    pool=list(candidates())
    print(f'Engine bit mutations, pool={len(pool)}, seed=6601, programs={len(vectors)}')
    if not 0<args.count<=len(pool) or args.random_cases<1:
        parser.error('Invalid sample size')
    sample=Random(6601).sample(pool,args.count)
    dest=ROOT/'build/competition'
    dest.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='omega-mutants-') as raw:
        folder=Path(raw)
        fixtures(folder,vectors)
        control=run(folder,(0,0,'control',0,'',''))
        if control[-2]!='survived':
            sys.exit(str(control))
        print('Unmodified control passed', control[-1], 'cycles',flush=True)
        stats=Counter()
        hashes=set()
        with (dest/'mutants.csv').open('w') as f, ThreadPoolExecutor(args.workers) as ex:
            out=csv.writer(f,lineterminator='\n')
            out.writerow(['line','offset','signal','bit','operator','replacement','sha256','status','cycle_or_error'])
            for i,row in enumerate(ex.map(lambda s:run(folder,s),sample)):
                if row[6] in hashes:
                    raise ValueError('Duplicate mutation')
                hashes.add(row[6])
                stats[row[7]]+=1
                out.writerow(row)
                if (i+1)%100==0:
                    print(i+1,dict(stats),flush=True)
        print('Results',dict(stats),'equivalence not assessed')
        if set(stats)-{'survived','killed'}:
            sys.exit('Inspect incomplete runs in mutants.csv')


if __name__=='__main__':
    main()
