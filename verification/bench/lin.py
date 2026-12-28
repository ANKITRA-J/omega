"""Supply synthetic LIN headers. No host queries or changes during the exchange."""
from pins import boot, sample, read, finish, bits, number, assemble
from lin_target import responder


def protected_id(address):
    f,e,d,c,b,a=bits(address,6)
    return address | ((a^b^c^e)<<6) | ((1^b^d^e^f)<<7)


def check(addr,expected,period,defect=''):
    code,cfg=responder(addr,expected)
    boot(code,cfg,idle=1)
    pid=protected_id(addr)
    if defect=='wrong id':
        pid=protected_id(addr+1)
    if defect=='parity':
        pid^=128
    header=[0]*(5 if defect=='short break' else 14)+[1,1]
    for x in (0x51 if defect=='sync' else 0x55,pid):
        header.extend([0,*reversed(bits(x)),1])
    if defect=='stop':
        header[-1]=0
    stimulus=bytes([1])*32+b''.join(bytes([b])*period for b in header)
    obs=sample(stimulus+bytes([1])*((10*(len(expected)+1)+5)*period))
    finish()
    # Every released sample sees the pull-up once the external header finishes.
    assert not any(v&1 for v in obs)
    assert not any(v&256 for v in obs[:len(stimulus)])
    wire=bytes(0 if v&256 else 1 for v in obs[len(stimulus):])
    flagged=any(v&0x4040==0x4040 for v in obs)
    if defect:
        assert flagged and 0 not in wire,defect
        return
    assert not flagged and read(2)>>16==period
    start=wire.index(0)
    assert period<=start<2*period
    payload=[]
    for i in range(len(expected)+1):
        cells=[]
        for j in range(10):
            k=start+(i*10+j)*period
            assert wire[k:k+period]==bytes([wire[k]])*period
            cells.append(wire[k])
        assert cells[0]==0 and cells[-1]==1
        payload.append(number(reversed(cells[1:9])))
    assert bytes(payload[:-1])==expected
    assert sum([pid,*payload])%255==0
    assert 0 not in wire[start+len(payload)*10*period:]
    print(f'PID {pid:02x} period={period} response={bytes(payload).hex()} start={start} words={len(assemble(code[0]))}',flush=True)


if __name__=='__main__':
    for period in (3125,3750,6250):
        for i,n in enumerate((2,4,8)):
            check(0x22+i,bytes((v*49+18)&255 for v in range(n)),period)
        for defect in ('short break','wrong id','parity','sync','stop'):
            check(0x22,b'\xff\x00',period,defect)
    print('PASS 9 LIN responses at 3 bit periods, 15 malformed/unmatched suppressed')
