"""Independent line decoders for finite USB LS and S/PDIF pin sequences."""
from pins import assemble, bits, number, program, boot, sample, read, finish
from patterns import usb_ls, spdif
from pattern_check import observe
from wire import compile_lanes


def usb_decode(symbols):
    if symbols[:8]!=[2,1,2,1,2,1,2,2] or symbols[-3:]!=[0,0,1]:
        raise ValueError('framing')
    prev=2
    run=1
    raw=[]
    for s in symbols[8:-3]:
        if s not in (1,2):
            raise ValueError('line')
        b=int(s==prev)
        prev=s
        if run==6:
            if b:
                raise ValueError('stuff')
        else:
            raw.append(b)
        run=run+1 if b else 0
    if run==6 or len(raw)%8:
        raise ValueError('length')
    packet=bytes(number(reversed(raw[i:i+8])) for i in range(0,len(raw),8))
    if packet==bytes([0xd2]):
        return None
    if len(packet)<3 or packet[0]!=0xc3:
        raise ValueError('PID')
    # Non-reflected residue check from the complete LSB-first data plus CRC.
    residue=0xffff
    for bit in raw[8:]:
        top=residue>>15
        residue=(residue<<1)&65535
        if bit!=top:
            residue^=0x8005
    if residue!=0x800d:
        raise ValueError('CRC16')
    return packet[1:-2]


def test_usb(payload):
    schedules=usb_ls(payload)
    code,cfg=compile_lanes(schedules)
    code[2]=program('nrzi_pid')
    cfg.append((0,40,6))
    boot(code,cfg,idle=1)
    obs=sample(bytes([1])*(schedules[0].cycles+100))
    finish()
    enabled=[v for v in obs if v&0xff00]
    assert len(enabled)==schedules[0].cycles and all(v&0xff00==0x300 for v in enabled)
    symbols=[]
    for start in range(0,len(enabled),40):
        cell=enabled[start:start+40]
        assert len({v&3 for v in cell})==1
        symbols.append(cell[0]&3)
    assert symbols[:3]==[1]*3
    packet=symbols[3:]
    assert usb_decode(packet)==payload
    observed=number(reversed(bits(read(1,2)&255)))
    assert observed==(0xd2 if payload is None else 0xc3)
    broken=list(packet)
    broken[-5]^=3
    try:
        usb_decode(broken)
    except ValueError:
        pass
    else:
        raise AssertionError('accepted damaged frame')
    print('USB LS',payload,'lane words',[len(assemble(x)) for x in code.values()],'monitor PID',hex(observed))


def test_spdif():
    for pair in ((0x155aa,0xde003),(0,0xfffff)):
        obs,start=observe('S/PDIF',spdif(*pair))
        states=[obs[start+(i*1250+625)//128]&1 for i in range(128)]
        for n,word in enumerate(pair):
            chunk=states[n*64:(n+1)*64]
            marker=[v ^ (states[63] if n else 0) for v in chunk[:8]]
            assert number(marker)==(0xe4 if n else 0xe8)
            assert all(chunk[i-1]!=chunk[i] for i in range(8,64,2))
            cells=[chunk[i]!=chunk[i+1] for i in range(8,64,2)]
            assert sum(cells)%2==0 and number(reversed(cells[4:24]))==word
            assert not any(cells[:4]+cells[24:27])


if __name__=='__main__':
    for data in (None,b'',b'\xff'*8,b'\x00'*8,bytes.fromhex('00ff55aa8101fd73')):
        test_usb(data)
    test_spdif()
    print('PASS USB LS symbols + PID monitor, 5 damaged captures rejected, S/PDIF stereo frame pairs')
