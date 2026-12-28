"""Check decoded octets and FCS residue of a finite synthetic 10 Mbit/s TX."""
from pins import assemble, boot, finish, number, rules, sample
from manchester import encode


def decode(samples):
    if len(samples)!=3456:
        raise ValueError('wrong transmit duration')
    raw=[]
    for i in range(0,len(samples),6):
        cell=samples[i:i+6]
        if cell==[0]*3+[1]*3:
            raw.append(1)
        elif cell==[1]*3+[0]*3:
            raw.append(0)
        else:
            raise ValueError('Manchester violation')
    octets=bytes(number(reversed(raw[i:i+8])) for i in range(0,len(raw),8))
    assert octets[:8]==bytes.fromhex('55555555555555d5')
    assert octets[8:22]==bytes.fromhex('aaaaaaaaaaaa aaaaaaaaaa56 88b5')
    crc=0xffffffff
    for bit in raw[64:]:
        low=(crc&1)^bit
        crc=(crc>>1)^(0xedb88320 if low else 0)
    if crc!=0xdebb20e3:
        raise ValueError('FCS')
    return octets[22:-4]


if __name__=='__main__':
    for msg in (b'',b'OMEGA',b'\x00\xff\x81\x59'):
        data=msg.ljust(46,b'\x55')
        src=encode(data)
        boot({0:src},rules(0,[0]))
        obs=sample(bytes(3520))
        finish()
        assert all(v&0xfe00==0 for v in obs)
        positions=[i for i,v in enumerate(obs) if v&256]
        assert positions==list(range(positions[0],positions[0]+3456))
        levels=[obs[i]&1 for i in positions]
        assert decode(levels)==data
        for n,expected in ((1,'Manchester violation'),(6,'FCS')):
            bad=levels.copy()
            for i in range(n):
                bad[1200+i]^=1
            try:
                decode(bad)
            except ValueError as e:
                assert str(e)==expected
            else:
                raise AssertionError('Mutation survived')
        print('PASS 72 bytes including preamble/SFD, 3456 clocks, FCS, two negative controls, words',len(assemble(src)))
    try:
        encode(bytes(range(46)))
    except ValueError as e:
        assert '256' in str(e)
        print('Expected capacity rejection for non-repeating payload')
    else:
        raise AssertionError('Review capacity example')
