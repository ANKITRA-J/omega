"""External digital peers for Microwire, quadrature and two pulse formats."""
from pins import program, rules, boot, finish, sample, read, bits, number
from patterns import rc6
from pattern_check import observe, pulses


def microwire(value,missing=False):
    boot({0:program('microwire')},rules(0,[0,1,3,6]))
    tx=[]
    datum=prev=0
    failed=False
    for t in range(2800):
        v=sample([datum<<2])[0]
        assert not v&0x400
        if v&2 and not prev&2:
            assert v&0x808==0x808
            tx.append(v&1)
            if len(tx)==9:
                assert number(tx)==0x195
                datum=int(missing)
            elif len(tx)>9:
                datum=bits(value,16)[len(tx)-10]
        failed |= bool(v&64)
        prev=v
    finish()
    assert failed==missing and len(tx)==(9 if missing else 25)
    if not missing:
        state=read(1)
        assert ((state&255)<<8 | state>>8&255)==value


def quadrature():
    for directions in (0x00,0xff,0x35,0x59):
        boot({0:program('quadrature')})
        stim=bytearray()
        for b in bits(directions):
            states=(0,2,3,1) if b else (0,1,3,2)
            for level in states:
                stim.extend([level]*29)
        sample(stim)
        finish()
        assert read(1)&255==directions
    boot({0:program('quadrature')})
    sample(bytes(4200))
    assert read()>>16==9


def led():
    boot({0:program('led')},rules(0,[0])+[(0,40,4),(0,43,0x23263514)])
    obs=sample(bytes(23000))
    finish()
    edges=pulses(obs,1)
    assert len(edges)==24
    assert all(b-a in (20,38) for a,b in edges)
    assert all(x-a==75 for (a,_),(x,_) in zip(edges,edges[1:]))
    assert number(int(b-a>30) for a,b in edges)==0x96e105


def infrared(toggle):
    obs,t=observe('RC6 mode 0',rc6(0x21,0x76,toggle))
    h=26667
    samples=[obs[t+i*h+h//2]&1 for i in range(58)]
    assert samples[:8]==[1]*6+[0]*2 and not any(samples[52:])
    levels=samples[8:16]+samples[16:20:2]+samples[20:52]
    assert samples[16]==samples[17] and samples[18]==samples[19]
    assert all(a!=b for a,b in zip(levels[::2],levels[1::2]))
    assert number(levels[::2])==(1<<20 | toggle<<16 | 0x2176)


if __name__=='__main__':
    for value in (0x1234,0,65535,0x9af0):
        microwire(value)
    microwire(0,True)
    print('PASS Microwire x16 READ 0x15, four replies and a bad dummy')
    quadrature()
    print('PASS quadrature x1 four direction sequences and a missing edge')
    led()
    print('PASS single WS2812-style 24-bit GRB, widths 20/38 and period 75')
    for x in (0,1):
        infrared(x)
    print('PASS RC-6 mode 0 envelopes for both toggles')
