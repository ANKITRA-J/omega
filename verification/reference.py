"""Independent, instruction-level timing model for Omega's non-codec execution paths.

The assembler creates the words for the DUT only. The oracle interprets operations
directly and schedules visible effects without modeling fetch or pipeline state.
"""
from collections import Counter
from pathlib import Path
from random import Random
import argparse
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from omega import assemble

SEED=0x0a6e6a
KINDS=('data','interval','start','end','anomaly','fault','cmd','sync')
ACTIONS=('low','high','z','od1')


def oracle(program, pins, low, high, slew, bias, incoming, coverage):
    pc=tx=rx=count=flags=kind=dt=maximum=threshold=0
    period=low
    minimum=margin=65535
    regs=[0]*8
    stack=[]
    states=[]
    anchor=mark=-1
    stride=phase=1
    def sample(p):
        return (pins>>int(p))&1
    def row(fault=0,halt=False,write=None,send=None,get=False):
        value=0
        for width,v in [(1,int(not halt)),(8,pc),(4,fault),(8,tx),(8,rx),(5,flags),
                        (3,kind),(16,dt),(16,period),(16,minimum),(16,maximum),(16,margin),
                        (1,int(write is not None)),(6,write or 0),(1,int(send is not None)),
                        (34,send or 0),(1,int(get))]:
            if not 0<=v<1<<width:
                raise ValueError((width,v))
            value=(value<<width)|v
        return value
    states.extend([row()]*2)
    while len(states)<=2048:
        now=len(states)
        if pc>=len(program):
            states.extend([row(),row(7,True)])
            break
        op,*args=program[pc].split()
        coverage[op]+=1
        cost=1
        jump=write=send=None
        error=0
        before=row(get=op=='get')
        if op in ('pin','out','in'):
            cost=int(args.pop()[1:])
            p=int(args[0])
            msb=args[1]=='msb'
            if op=='pin':
                write=p*4+ACTIONS.index(args[1])
            elif op=='out':
                bit=(tx>>7) if msb else (tx&1)
                write=p*4+(3 if args[2]=='od' and bit else bit)
                tx=(tx*2)%256 if msb else tx//2
            else:
                rx=(rx*2+sample(p))%256 if msb else rx//2+128*sample(p)
        elif op=='imm': tx=int(args[0])
        elif op=='count': count=int(args[0])
        elif op=='loop':
            if count==0: error=8
            else:
                count-=1
                if count: jump=int(args[0])
        elif op=='call':
            if len(stack)>=4: error=8
            else:
                stack.append(pc+1)
                jump=int(args[0])
        elif op=='ret':
            if stack: jump=stack.pop()
            else: error=8
        elif op=='jmp': jump=int(args[0])
        elif op=='if':
            if sample(args[0])==int(args[1]): jump=int(args[2])
        elif op in ('wait','seek'):
            if sample(args[0])!=int(args[1]):
                # A blocked wait advances only at divider sample instants.
                first=now+(phase-now)%stride
                cost=first-now+1+((1<<int(args[2]))-1)*stride
                error=9
            elif op=='wait':
                # Count divider events before the matching cycle. The matched
                # level itself contributes a final tick even off the grid.
                dt=1+(now-1-phase)//stride-(mark-phase)//stride
                flags=sample(args[0])
                mark=phase=now
        elif op=='scale':
            stride=1<<int(args[0])
            mark=now
            phase=now+1
        elif op=='store': regs[int(args[0])]=tx
        elif op=='save': regs[int(args[0])]=rx
        elif op=='load': tx=regs[int(args[0])]
        elif op=='readreg': rx=regs[int(args[0])]
        elif op=='invert': tx=255-tx
        elif op=='clear': rx=flags=0
        elif op=='swap': rx,tx=tx,rx
        elif op=='mark': mark=phase=now
        elif op=='period': dt=period
        elif op=='anchor': anchor=now
        elif op=='delay': cost=int(args[0])
        elif op=='tick':
            goal=anchor+(period if args[0]=='p' else int(args[0]))
            if now>goal: error=10
            else:
                cost=goal-now+1
                anchor=goal
        elif op=='get':
            kind=incoming>>29
            flags=(incoming>>24)&31
            dt=(incoming>>8)&65535
            tx=rx=incoming&255
        elif op=='put':
            send=(int(args[0])<<32)|(KINDS.index(args[1])<<29)|(flags<<24)|(dt<<8)
            send|=rx if args[2]=='rx' else tx
        elif op=='adapt':
            raw=dt//(2**int(args[0]))+bias
            bounded=min(high,max(low,raw))
            if slew: bounded=min(period+slew,max(period-slew,bounded))
            flags=(flags&15)|(16 if bounded!=raw else 0)
            period=bounded
            minimum=min(dt,minimum)
            maximum=max(dt,maximum)
            margin=min(margin,max(0,min(dt-low,high-dt)))
            cost=2
        elif op=='after': threshold=int(args[0])
        elif op=='late':
            if dt>=threshold: jump=int(args[0])
        elif op=='reject':
            if flags&30: error=13
        elif op not in ('halt','nop'): raise ValueError(op)
        if send is not None:
            before|=(1<<35)|(send<<1)
        if write is not None:
            before|=(1<<42)|(write<<36)
        if error or op=='halt':
            states.extend([before]*cost)
            states.append(row(error,True))
            break
        if op in ('adapt','tick'):
            states.extend([before]*cost)
            cost=1
        else:
            states.append(before)
        pc=pc+1 if jump is None else jump
        states.extend([row()]*(cost-1+(2 if jump is not None else 0)))
    else:
        raise RuntimeError('nonterminating oracle program')
    return states


def cases(random_cases=128):
    rng=Random(SEED)
    for source in (['ret'],['loop 0'],['call 0'],['nop'],['anchor','delay 4','tick 2'],
                   ['wait 0 1 4'],['seek 0 1 5'],['get','reject'],['anchor','tick p','halt']):
        yield source,(0,8,100,0,-3,0xffffffff)
    for _ in range(random_cases):
        pins=rng.randrange(65536)
        cfg=(pins,rng.randint(1,32),rng.randint(150,12000),rng.choice([0,1,7,100]),
             rng.randint(-128,127),rng.getrandbits(32))
        p=['anchor','delay 3','tick 7','get','adapt '+str(rng.randrange(7)),
           'period','after 25','late 9','invert','mark','delay 10',
           'wait 0 '+str(pins&1)+' 3','adapt 1','seek 0 '+str(pins&1)+' 3',
           'count '+str(rng.randint(1,4))]
        for i in range(46):
            r=rng.randrange(8)
            mode=rng.choice(['lsb','msb'])
            n=rng.randint(1,14)
            p.append(rng.choice(['nop','clear','swap','invert','get','period',
                f'imm {rng.randrange(256)}',f'adapt {rng.randrange(7)}',
                f'store {r}',f'save {r}',f'load {r}',f'readreg {r}',
                f'in {rng.randrange(16)} {mode} @{n}',
                f'out {rng.randrange(14)} {mode} {rng.choice(("pp","od"))} @{n}',
                f'pin {rng.randrange(14)} {rng.choice(ACTIONS)} @{n}',
                f'put {r%4} {rng.choice(KINDS)} {rng.choice(("rx","tx"))}']))
        p+=['loop 15',f'if {r} 1 64','clear','call 67','jmp 66','halt',
            'call 70','swap','ret','invert','ret']
        yield p,cfg


def timer_cases():
    # Exercise the full divider exponent range and sample off its tick grid.
    cfg=(0x5a5b,1,65535,0,0,0x5affff55)
    for exponent in range(13):
        yield [f'scale {exponent}', 'delay 17','wait 0 1 3','delay 33',
               'wait 0 1 3','mark','delay 63','wait 0 1 3','halt'],cfg
    for exponent in (1,3,6):
        yield [f'scale {exponent}', 'delay 6','seek 0 0 3'],cfg
    yield ['anchor','delay 1023','tick 1537','halt'],cfg
    yield ['mark','delay 1511','wait 0 1 3','adapt 0','period','halt'],cfg
    yield ['wait 0 0 10'],cfg
    yield ['get','after 255','late 4','halt','adapt 0','period','halt'],cfg
    for v in (0,1,7,31,64,127,128,129,254,255):
        yield ['get',f'after {v}','late 4','invert','halt'],(*cfg[:-1],v<<8)
        yield ['get',f'after {v}','late 4','invert','halt'],(*cfg[:-1],max(0,v-1)<<8)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--random-cases', type=int, default=128)
    parser.add_argument('--timers',action='store_true')
    args=parser.parse_args()
    if args.random_cases < 1:
        parser.error('Use a positive program count')
    build=ROOT/('build/reference' if args.random_cases==128 and not args.timers else 'build/competition/reference')
    build.mkdir(exist_ok=True,parents=True)
    vectors=list(cases(args.random_cases))
    if args.timers:
        vectors.extend(timer_cases())
    coverage=Counter()
    with (build/'programs.txt').open('w') as out:
        for source,config in vectors:
            code=assemble('\n'.join(source))
            fields=[len(code),*config,*code]
            fields[5]&=255
            print(' '.join(f'{v:x}' for v in fields),file=out)
    subprocess.run(['iverilog','-g2012','-Isrc','-s','lane_tb','-o',build/'lane.vvp',
                    'src/engine.v','verification/lane_tb.v'],cwd=ROOT,check=True)
    subprocess.run(['vvp','lane.vvp'],cwd=build,check=True)
    total=0
    with (build/'cycles.txt').open() as stream:
        for index,(source,config) in enumerate(vectors):
            for cycle,want in enumerate(oracle(source,*config,coverage)):
                got=stream.readline().strip()
                if not got or any(v in got.lower() for v in 'xz') or int(got,16)!=want:
                    (build/'failing.asm').write_text('\n'.join(source)+'\n')
                    raise SystemExit(f'Case {index}, cycle {cycle}, expected {want:041x}, received {got}')
                total+=1
        if stream.read().strip():
            raise SystemExit('Extra RTL cycles after final expected result')
    print(f'Seed {SEED:#x}. {len(vectors)} programs, {total} cycles, {len(coverage)} operations matched.')
    print(' '.join(f'{k}={v}' for k,v in sorted(coverage.items())))

if __name__=='__main__':
    main()
