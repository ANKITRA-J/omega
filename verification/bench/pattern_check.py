"""Decode external digital samples of one-shot, host-compiled transmitters."""
from pins import boot, sample, finish, number, assemble
from patterns import dshot600, lin, dmx, i2s, wiegand26, nec
from wire import compile_lanes, PulseCode, Schedule


def observe(name,sched):
    programs,cfg=compile_lanes({0:sched})
    boot(programs,cfg)
    obs=sample(bytes(sched.cycles+40))
    finish()
    start=next(i for i,w in enumerate(obs) if w&0xff00)
    print(name,'words',len(assemble(programs[0])),'scheduled clocks',sched.cycles)
    assert not obs[-1]&0xff00
    return obs,start


def pulses(obs,mask):
    prev=False
    pairs=[]
    for i,v in enumerate(obs):
        if v&mask and not prev:
            rise=i
        if not v&mask and prev:
            pairs.append((rise,i))
        prev=v&mask
    assert not prev
    return pairs


def learn():
    # The training source is a different synthetic image on P0.
    # The learner receives timestamps only. Held-out data uses the inferred code.
    source=Schedule({0:'pp'})
    for n in (51,17,17,51,17):
        source.hold(0,1,n)
        source.hold(0,0,83-n)
    observed,_=observe('train',source)
    train=pulses(observed,1)
    code=PulseCode.learn(train)
    holdout=[0,1,1,0,1,0,1,0,0,1,1]
    obs,t=observe('learn/replay',code.encode(holdout))
    edges=pulses(obs,1)
    assert [(a-t,b-a) for a,b in edges]==[(83*k,51 if v else 17) for k,v in enumerate(holdout)]
    for invalid in (train[:2],train[:-1]+[(355,418)],train[1:3]*2):
        try:
            PulseCode.learn(invalid)
        except ValueError:
            continue
        raise AssertionError('accepted malformed training')


def dshot():
    for x in (0,48,765,2047):
        obs,t=observe('DShot600',dshot600(x))
        edges=pulses(obs,1)
        assert [a-t for a,b in edges]==list(range(0,1600,100))
        assert all(b-a in (38,75) for a,b in edges)
        word=number(int(b-a>50) for a,b in edges)
        assert word>>5==x and not word&16
        assert (word ^ (word>>4) ^ (word>>8) ^ (word>>12)) & 15 == 0


def stereo():
    for left,right in ((0xa531,0x1742),(0x1111,0xf000),(0,65535)):
        obs,t=observe('I2S',i2s(left,right))
        edges=pulses(obs,2)
        assert len(edges)==33 and edges[-1][0]-edges[0][0]==1250
        assert all(y[0]-x[0] in (39,40) for x,y in zip(edges,edges[1:]))
        words=[[],[]]
        for prev,cur in zip(edges,edges[1:]):
            side=obs[prev[0]]>>2&1
            words[side].append(obs[cur[0]]&1)
        assert list(map(len,words))==[16,16] and list(map(number,words))==[left,right]


def serial(sched,name,offset,period,count,stops):
    obs,t=observe(name,sched)
    rises=pulses(obs,1)
    assert rises[0][0]-t==offset[0] and rises[0][1]-t==sum(offset)
    pos=t+sum(offset)
    result=[]
    for _ in range(count):
        levels=[]
        for _ in range(9+stops):
            assert obs[pos]&256
            b=obs[pos]&1
            assert all((obs[i]&257)==256+b for i in range(pos,pos+period))
            pos+=period
            levels.append(b)
        assert not levels[0] and all(levels[9:])
        result.append(number(reversed(levels[1:9])))
    return bytes(result)


def test_serial():
    for size in (2,4,8):
        data=bytes((73*i+0x3c)%256 for i in range(size))
        frame=serial(lin(0x22,data),'LIN',(43750,6250),3125,size+3,1)
        assert frame[0]==85 and frame[1]&63==0x22 and frame[2:-1]==data
        a,b,c,d,e,f,p,q=[(frame[1]>>k)&1 for k in range(8)]
        assert p==a^b^c^e and q==1^b^d^e^f
        assert sum(frame[1:])%255==0
        assert serial(dmx(data),'DMX512',(6000,900),240,size+1,2)==bytes([0])+data


def slow():
    obs,t=observe('Wiegand26',wiegand26(0xb16a07))
    edges=sorted((a,b,p) for p in range(2) for a,b in pulses(obs,256<<p))
    assert [(a-t,b-a) for a,b,_ in edges]==[(i*72000,6000) for i in range(26)]
    assert not any(v&3 for v in obs)
    stream=[p for _,_,p in edges]
    assert sum(stream[:13])%2==0 and sum(stream[13:])%2==1
    assert number(stream[1:-1])==0xb16a07
    obs,t=observe('NEC envelope',nec(0x5b,0x83))
    edges=pulses(obs,1)
    assert len(edges)==34 and edges[0]==(t,t+540000) and edges[1][0]==t+810000
    assert all(b-a==33750 for a,b in edges[1:])
    gaps=[c-b for (_,b),(c,_) in zip(edges[1:],edges[2:])]
    assert set(gaps)=={33750,101250}
    decoded=[number(int(g>60000) for g in reversed(gaps[i:i+8])) for i in range(0,32,8)]
    assert decoded==[0x5b,0xa4,0x83,0x7c]


if __name__=='__main__':
    learn()
    dshot()
    stereo()
    test_serial()
    slow()
    print('PASS finite pin schedules and host decoder checks')
