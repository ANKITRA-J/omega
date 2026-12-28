"""Decode the observed digital outputs without invoking the host encoders."""
from pins import number
from pattern_check import observe, pulses
from patterns import dali, sent, can_base, tdm4


def test_dali():
    word=0x01a0
    obs,t=observe('DALI',dali(word))
    half=[obs[t+50000+i*25000+12500]&1 for i in range(34)]
    assert all(a!=b for a,b in zip(half[::2],half[1::2]))
    assert number(half[1::2])==65536+word
    assert all(v&257==257 for v in obs[t+900000:t+1000000])


def test_sent():
    table=(0,13,7,10,14,3,9,4,1,12,6,11,15,2,8,5)
    for data in ([0,15,1,0,13,2],[8,10,14,0,6,5]):
        obs,t=observe('SENT',sent(2,data))
        downs=[t]+[b for _,b in pulses(obs,1)[:-1]]
        tick,rem=divmod(downs[1]-downs[0],56)
        assert not rem and tick==180
        digits=[]
        for a,b in zip(downs[1:],downs[2:]):
            n,r=divmod(b-a,tick)
            assert (not r) and 12<=n<=27
            digits.append(n-12)
        assert digits[:-1]==[2,*data]
        c=5
        for d in digits[1:-1]:
            c=table[c]^d
        assert table[c]==digits[-1]


def decode_can(wire):
    # Run-length de-stuff, then polynomial long division over frame plus CRC.
    payload=[]
    run=cursor=0
    previous=None
    required=19
    while len(payload)<required:
        b=wire[cursor]
        cursor+=1
        run=run+1 if b==previous else 1
        previous=b
        payload.append(b)
        if run==5:
            if wire[cursor]==b:
                raise ValueError('stuff')
            previous=wire[cursor]
            run=1
            cursor+=1
        if len(payload)==19:
            required+=8*number(payload[15:19])+15
    if wire[cursor:]!=[1]*13:
        raise ValueError('delimiter')
    poly=number(payload)
    while poly.bit_length()>15:
        poly^=0xc599<<(poly.bit_length()-16)
    if poly:
        raise ValueError('crc')
    assert payload[0]==0 and payload[12:15]==[0]*3
    return number(payload[1:12]),bytes(number(payload[i:i+8]) for i in range(19,required-15,8))


def test_can():
    for period in (120,240,480):
        for ident,data in ((0,b''),(0x123,b'\xde\xad\xbe\xef'),(0x55a,b'\x00\xff'*4)):
            sched=can_base(ident,data,period)
            obs,t=observe('CAN TXD',sched)
            wire=[]
            for i in range(t,t+sched.cycles,period):
                b=obs[i]&1
                assert all((v&257)==256+b for v in obs[i:i+period])
                wire.append(b)
            assert decode_can(wire)==(ident,data)
            wire[-15]^=1
            try:
                decode_can(wire)
            except ValueError:
                pass
            else:
                raise AssertionError('undetected damaged frame')


def test_tdm():
    data=bytes.fromhex('0ae3ba71')
    obs,t=observe('TDM',tdm4(data))
    levels=[obs[a] for a,b in pulses(obs,2)]
    assert len(levels)==33 and [v>>2&1 for v in levels]==[1]+[0]*32
    assert number(v&1 for v in levels[1:])==int.from_bytes(data,'big')


if __name__=='__main__':
    test_tdm()
    test_sent()
    test_can()
    test_dali()
    print('PASS digital TXD frame checks, 9 corrupted CAN captures rejected by decoder')
