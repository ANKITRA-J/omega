"""One-device digital 1-Wire peer. Replay after calibrating slot offsets once."""
from pins import boot, program, sample, rules, finish, number


def crc8(data):
    c=0
    for x in data:
        c ^= x
        for _ in range(8):
            c=(c>>1)^(0x8c if c&1 else 0)
    return c


def run(presence=True, starts=(), data=b''):
    boot({0:program('rom_spi')},rules(0,[0],'od')+rules(0,[1,2,3,6]),9)
    pads=bytearray([9])*(380000 if presence else 65000)
    if presence:
        pads[31000:37000]=bytes([8])*6000
    for i,t in enumerate(starts):
        if not (data[i//8]>>(i%8)&1):
            pads[t+65:t+3000]=bytes([8])*(3000-65)
    obs=sample(pads)
    finish()
    slots=[]
    captured=[]
    absent=False
    last=0
    for i,v in enumerate(obs):
        assert not (v&1 or v&0x20000)
        if (last^v)&0x100:
            if v&0x100:
                slots.append([i])
            else:
                slots[-1].append(i)
        if v&2 and not last&2:
            assert v&0xe08==0xe00
            captured.append((v>>2)&1)
        absent |= bool(v&0x40)
        last=v
    assert absent!=presence
    if not presence:
        assert len(slots)==1 and not captured
        return
    assert len(slots)==73 and len(captured)==64
    widths=[b-a for a,b in slots]
    assert widths[0]>=28800
    assert all(60<=w<=900 or 3600<=w<=7200 for w in widths[1:9])
    assert number(w<900 for w in reversed(widths[1:9]))==0x33
    assert all(w==64 for w in widths[9:])
    assert all(3600<=b[0]-a[0]<=7200 for a,b in zip(slots[1:],slots[2:]))
    return [a for a,b in slots[9:]],bytes(number(captured[i:i+8]) for i in range(0,64,8))


if __name__=='__main__':
    offsets,idle=run()
    assert idle==bytes([255])*8
    run(False)
    for prefix in ('28010203040506','107abd004321ff'):
        rom=bytes.fromhex(prefix)
        for flip in (0,1):
            data=rom+bytes([crc8(rom)^flip])
            actual,out=run(True,offsets,data)
            assert actual==offsets and out==data
            assert bool(crc8(out))==bool(flip)
            print('READ ROM -> SPI',out.hex(),'host_syndrome',crc8(out))
    print('PASS 2 valid, 2 host CRC rejects, 1 absent device, 1 calibration')
