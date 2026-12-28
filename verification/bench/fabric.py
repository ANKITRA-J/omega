"""Four independent Python deques and a round-robin scan vs. actual queue RTL."""
from collections import deque, Counter
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
import subprocess
import argparse

ROOT=Path(__file__).resolve().parents[2]


def packed(values,width):
    return sum(x << (i*width) for i,x in enumerate(values))


def vectors(out,total,seed):
    r=Random(seed)
    fifo=[deque() for _ in range(4)]
    cursor=[0]*4
    pending=[None]*4
    stats=Counter()
    routes=set()
    print(total+5,file=out)
    for t in range(total+5):
        reset=t<total and t%2053==2000
        draining=t>=total
        burst=t%97<13
        for s in range(4):
            if draining or reset:
                pending[s]=None
            elif pending[s] is None and (burst or r.randrange(5)):
                d=(t//97)%4 if burst else r.randrange(4)
                pending[s]=(d,r.getrandbits(32))
        dest=[item[0] if item else 0 for item in pending]
        data=[item[1] if item else 0 for item in pending]
        push=packed((int(v is not None) for v in pending),1)
        pop=15 if draining else (0 if reset or burst else r.randrange(16))
        grants=0
        valid=packed((int(bool(q)) for q in fifo),1)
        fill=packed(map(len,fifo),3)
        heads=packed((q[0] if q else 0 for q in fifo),32)
        for d,q in enumerate(fifo):
            if reset:
                stats['discarded']+=len(q)
                q.clear()
                cursor[d]=0
                continue
            requests=[(cursor[d]+i)%4 for i in range(4)]
            requests=[s for s in requests if push>>s&1 and dest[s]==d]
            if len(requests)>1:
                stats['contended']+=1
            can_write=len(q)<4
            if not can_write and requests:
                stats['full_stalls']+=1
            if q and pop>>d&1:
                q.popleft()
                stats['received']+=1
                if requests and can_write:
                    stats['simultaneous']+=1
            if requests and can_write:
                s=requests[0]
                routes.add((s,d))
                grants|=1<<s
                q.append(data[s])
                pending[s]=None
                cursor[d]=(s+1)%4
                stats['accepted']+=1
        fields=[int(reset),push,pop,packed(dest,2),packed(data,32),grants,valid,fill,heads]
        print(' '.join(f'{x:x}' for x in fields),file=out)
    if (any(fifo) or stats['accepted']!=stats['received']+stats['discarded']
            or len(routes)!=16 or not min(stats[k] for k in ('full_stalls','contended','simultaneous'))):
        raise RuntimeError('Incomplete reference run')
    print(f'seed={seed:#x}, routes={len(routes)}',dict(stats),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--cycles',type=int,default=100000)
    a=p.parse_args()
    with TemporaryDirectory(prefix='omega-queue-') as path:
        with (Path(path)/'fabric.txt').open('w') as out:
            vectors(out,a.cycles,0x44f1)
        subprocess.run(['iverilog','-g2012','-s','fabric_tb','-o','fabric.vvp',
                        ROOT/'src/fabric.v',ROOT/'verification/bench/fabric_tb.v'],cwd=path,check=True)
        subprocess.run(['vvp','-N','fabric.vvp'],cwd=path,check=True)
