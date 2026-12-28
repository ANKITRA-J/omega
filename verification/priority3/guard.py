"""Guard reference based on the time of each pad's last level or direction change."""
from collections import Counter
from random import Random
from modules import pack


def guard():
    rng = Random(0x600d)
    coverage = Counter()
    t = state = 0
    levels = [None]*14   # None denotes released
    changed = [-100]*14
    config = []

    def step(writes=None, release=0, abort=0, reset=0):
        nonlocal t, state, levels, changed
        writes = writes or {}
        request = sum(1<<j for j in writes)
        targets = sum(p<<(4*j) for j,(p,_) in writes.items())
        actions = sum(a<<(2*j) for j,(_,a) in writes.items())
        rules = sum(pack((4,turn),(4,width),(12,limit),(2,mode),(2,owner))<<(24*p)
                    for p,(owner,mode,limit,width,turn) in enumerate(config))
        active = int(t%9 != 0)
        sense = rng.randrange(256)
        table = rng.getrandbits(512)
        row = (table>>(32*state)) & 0xffffffff
        masked = row & 255
        enabled = active and row>>31
        match = (sense & masked)==(row>>8 & masked)
        mask = row>>24 & 15 if enabled and match else 0
        freeze = row>>28 & 1 if enabled and match else 0
        inputs = pack((1,reset),(336,rules),(4,request),(4,release),(4,abort),
                      (16,targets),(8,actions),(1,active),(512,table),(8,sense))
        if reset:
            levels, changed, state = [None]*14, [-100]*14, 0
            t += 1
            return inputs,0,0
        reasons = []
        for lane in range(4):
            pad, act = writes.get(lane,(-1,2))
            expires = any(o==lane and levels[p]==0 and lim and t-changed[p]>=lim
                          and not (pad==p and act!=0)
                          for p,(o,m,lim,w,d) in enumerate(config))
            cause = 0
            if pad>=0:
                owner,mode,_,width,turn = config[pad] if pad<14 else (-1,0,0,0,0)
                if owner!=lane or not (mode==2 or (mode==1 and pad<8)):
                    cause = 1
                elif mode==1 and act==1:
                    cause = 2
                elif levels[pad] is not None and act!=levels[pad] and t-changed[pad]<width:
                    cause = 4
                elif levels[pad] is None and act<2 and t-changed[pad]<turn:
                    cause = 5
            if expires and cause not in (1,2):
                cause = 3
            if abort>>lane & 1:
                cause = 6
            reasons.append(cause)
            coverage[cause] += 1
        veto = sum((r!=0)<<j for j,r in enumerate(reasons))
        causes = sum(r<<(4*j) for j,r in enumerate(reasons))
        drive = sum((v==1)<<p for p,v in enumerate(levels))
        oe = sum((v is not None)<<p for p,v in enumerate(levels))
        result = pack((14,drive),(14,oe),(4,veto),(16,causes),(4,state),(4,mask),(1,freeze))
        for p,(owner,mode,_,_,_) in enumerate(config):
            value = levels[p]
            if mode in (0,3) or (veto|release)>>owner & 1:
                value = None
            elif owner in writes and writes[owner][0]==p:
                a = writes[owner][1]
                value = a if a<2 else None
            if levels[p]!=value:
                levels[p],changed[p] = value,t
        if enabled:
            state = (row>>(16 if match else 20)) & 15
        t += 1
        return inputs,result,(1<<57)-1

    # Exercise both sides of the bidirectional/dedicated boundary, every owner,
    # prioritized faults, active/idle minima, and clearing an entire owner.
    config = [(p%4,1 if p in (0,7,8) else 2,0,0,0) for p in range(14)]
    yield step(reset=1)
    yield step({0:(0,1),3:(7,0)})
    yield step({0:(8,0),3:(7,1)})
    yield step({0:(4,1),1:(5,1),2:(6,1),3:(3,1)})
    yield step({0:(11,0),2:(1,0)},abort=5,release=2)
    yield step(release=15)
    for limit in (1,2,3,7,15):
        config = [(p%4,2,0,limit,limit) for p in range(14)]
        for offset in (limit-1,limit,limit+1):
            if not offset:
                continue
            yield step(reset=1)
            yield step({0:(0,0),1:(1,1)})
            for _ in range(offset-1):
                yield step()
            yield step({0:(0,1),1:(1,2)})
            for _ in range(offset-1):
                yield step()
            yield step({1:(1,0)})
            yield step()
    for _ in range(18):
        config = [(p%4,rng.randrange(4),rng.randrange(6),rng.randrange(5),rng.randrange(5))
                  for p in range(14)]
        yield step(reset=1)
        for _ in range(32):
            writes = {j:(rng.choice([j,j+4,j+8,rng.randrange(16)]),rng.randrange(4))
                      for j in range(4) if rng.randrange(3)}
            yield step(writes,release=int(rng.randrange(50)==0)*rng.randrange(16),
                       abort=int(rng.randrange(40)==0)*rng.randrange(16))
    # Hold until expiry vs release on the last legal edge, without force.
    for limit in (2,17,4095):
        config = [(p%4,1,limit,0,0) for p in range(14)]
        yield step(reset=1)
        yield step({0:(0,0),1:(1,0),2:(2,0),3:(3,0)})
        for _ in range(limit-1):
            yield step()
        yield step({0:(0,2),1:(1,0),2:(2,1),3:(0,0)})
        yield step()
    if set(coverage)!=set(range(7)):
        raise ValueError('Missing guard cause')
    print('Guard cause observations by lane',dict(coverage))
