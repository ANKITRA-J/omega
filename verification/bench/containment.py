"""Paired pin regression. Reproduce trial i with --start i --count 1."""
import argparse
from collections import Counter
import csv
from random import Random
from pins import ROOT, boot, read, sample, pin, number, bits
from demo import demo
from arty_link import checksum

SEED = 0xA617
# Change exactly one instruction in a matched program. Preserve the pinned policy.
# (rule kwargs, benign instruction, faulty instruction, PC)
VARIANTS = {
    1: ({}, 'pin 2 z', 'pin 0 high', 2),
    2: ({}, 'pin 2 z', 'pin 2 high', 2),
    3: ({'limit': 6}, 'pin 2 z', 'nop', 2),
    4: ({'minimum': 8}, 'pin 2 low @3', 'pin 2 z', 2),
    5: ({'turn': 8}, 'pin 2 z', 'pin 2 low', 3),
}


def trial(index, trace_file=None):
    r = Random(SEED + index)
    cause = 1 + index % len(VARIANTS)
    rule, good, bad, pc = VARIANTS[cause]
    data = r.randbytes(4)
    periods = [r.randrange(48, 161) for _ in data]
    target = r.randrange(4)
    stimulus = bytearray([16]*18)
    for j, (period, value) in enumerate(zip(periods, data)):
        for octet in (0x55, value):
            for bit in [0, *reversed(bits(octet)), 1]:
                stimulus.extend([bit<<4]*period)
        if j == target:
            # Within the first seven SPI bits. Delay includes the synchronizer.
            onset = len(stimulus) + r.randrange(0, 6*period)
        stimulus.extend([16]*(9*period))
    stimulus[onset:onset+12] = bytes([144])*12
    images, cfg = demo('audit')
    cfg = [(l, p, pin(3, 'od', **rule) if p==2 else v) for l,p,v in cfg]
    prefix = 'wait 7 1 16\npin 2 low @6\n'
    if cause==5:
        prefix += 'pin 2 z @3\n'
    streams = []
    for faulty, action in enumerate((good,bad)):
        images[3] = prefix + action + '\nhalt'
        boot(images, cfg, 16)
        outs = sample(stimulus)
        streams.append(outs)
        status = read()
        expected = (cause << 28 | 0x57) if faulty else 0x17
        assert status & ~128 == expected, (index, hex(status), hex(expected))
        assert read(7,2) == checksum(data), index
    ref, obs = streams
    fault_word = read((read(5)-1)&511, cmd='trace')
    assert (fault_word>>28, fault_word>>26&3, fault_word>>18&255)==(cause,3,pc), (index,hex(fault_word))
    # Compare every drive bit and enable except E3's P2, plus dedicated outputs
    # except IRQ and host MISO. Check even inactive outputs. Decode SPI from external activity.
    edges = []
    groups = []
    trip = None
    last = 8
    for i, (a,b) in enumerate(zip(ref,obs)):
        assert ((a^b)&0xfcfbfb)==0 and not a&0x20000, (index,i,a,b)
        assert not (b&4 and b&1024), (index,i,'OD high')
        if b&0x20000 and trip is None:
            trip = i
            assert onset <= i < onset+16 and not b&8 and len(groups)==target, (index,i,onset)
        if trip is not None:
            assert b&0x20000 and not b&1024, (index,i)
        if not b&8:
            if (last^b)&2:
                edges.append((i,b&1))
                assert b&0xb00==0xb00
        elif edges:
            groups.append(edges)
            edges = []
        last = b
    assert trip is not None and len(groups)==4 and not edges, index
    for group, period, byte in zip(groups,periods,data):
        assert len(group)==16 and number(bit for _,bit in group[::2])==byte, index
        assert all(y[0]-x[0]==period//2 for x,y in zip(group,group[1:])), index
    if trace_file:
        with trace_file.open('w') as f:
            out = csv.writer(f,lineterminator='\n')
            out.writerow(['cycle','external','reference','faulty'])
            last = None
            for i,row in enumerate(zip(stimulus,ref,obs)):
                if row!=last:
                    out.writerow([i,*row])
                    last = row
        print(f'Example {index}: {data.hex()} periods={periods} trigger={onset} IRQ={trip} trace=0x{fault_word:08x}')
    return cause, len(obs), trip-onset


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--start',type=int,default=0)
    p.add_argument('--count',type=int,default=10)
    p.add_argument('--save-example',action='store_true')
    a=p.parse_args()
    assert a.start>=0 and a.count>0
    counts,latencies,total = Counter(),Counter(),0
    print(f'Verilator paired audit seed={SEED:#x} + index, start={a.start}, count={a.count}')
    for i in range(a.start,a.start+a.count):
        path = ROOT/'build/competition/veto.csv' if a.save_example and i==a.start else None
        cause,n,latency = trial(i,path)
        counts[cause]+=1
        latencies[latency]+=1
        total+=n
        if (i+1)%500==0:
            print('Passed through',i,flush=True)
    print(f'PASS pairs={a.count} compared_cycles={total} per_cause={dict(counts)} trigger_to_irq={dict(latencies)}')
