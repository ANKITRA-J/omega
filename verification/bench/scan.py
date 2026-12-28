"""Two synthetic read-only peers. No external adapters or probe access."""
from pins import boot, program, rules, sample, read, finish, number


def loader(name):
    progs={0:program(name), **{i:'get\nhalt' for i in (1,2,3)}}
    boot(progs, rules(0, [0,1,3] if name=='jtag_id' else [0,1,6]))


def read_word():
    return sum((read(1,lane)&255) << (8*i) for i,lane in enumerate((1,2,3,0)))


def jtag(value):
    loader('jtag_id')
    # Follow TMS through the actual TAP state transitions. Update TDO
    # on falling edges only. Other paths are outside this transaction.
    state='reset'
    tap={'reset':('idle','reset'), 'idle':('idle','select'),
         'select':('capture','ir'), 'capture':('shift','exit'),
         'shift':('shift','exit'), 'exit':('pause','update'),
         'update':('idle','select')}
    n=clocks=prev=tdo=0
    for cycle in range(2100):
        v=sample([tdo<<2])[0]
        assert not v&0x20400
        if v&2 and not prev&2:
            assert v&0xb08==0xb00
            if clocks<5:
                assert v&1
            if state=='shift':
                n+=1
            state=tap[state][v&1]
            clocks+=1
        if prev&2 and not v&2:
            tdo=(value>>n)&1 if state=='shift' else 0
        prev=v
    finish()
    assert (clocks,n,state)==(43,32,'idle'), (clocks,n,state)
    return read_word()


def swd(value,ack=1,corrupt=0):
    loader('swd_id')
    parity=(value.bit_count()&1)^corrupt
    response = [ack>>k&1 for k in range(3)]
    if ack==1:
        response += [value>>k&1 for k in range(32)]+[parity]
    request=[]
    n=prev=level=0
    rejected=False
    for cycle in range(2550):
        v=sample([level])[0]
        if v&0x4040==0x4040:
            rejected=True
        if v&2 and not prev&2:
            if n<8:
                assert v&256
                request.append(v&1)
            elif n<10+len(response):
                assert not v&256, (n,v)
            else:
                assert v&256 and not v&1
            n+=1
        if prev&2 and not v&2:
            k=n-9
            level=response[k] if 0<=k<len(response) else 0
        prev=v
    assert number(reversed(request))==0xa5 and rejected==(ack!=1)
    assert n==10+len(response)+int(ack==1), n
    if rejected:
        finish(14)  # byte sinks are still waiting. End this session by reset.
        return
    finish()
    data=read_word()
    assert data==value,(value, data)
    assert ((read(1)>>15&1)!=(data.bit_count()&1))==bool(corrupt)


if __name__=='__main__':
    for x in (0x2ba01477,0x01234567,0x12345679,0xaa5555ab,0x80500105):
        assert jtag(x)==x
        assert jtag(x^1)==(x^1) and not ((x^1)&1)  # detectable invalid IDCODE, checked by host
        swd(x)
        swd(x,corrupt=1)
    swd(0,ack=2)
    swd(0,ack=4)
    print('PASS JTAG reset/IDCODE scan: 5 exact reads, 5 invalid bit-0 controls (host)')
    print('PASS SWD DP read: 5 exact reads, 5 bad parity (host), WAIT and FAULT signaled')
