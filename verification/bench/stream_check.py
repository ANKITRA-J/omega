"""Bounded trained bursts with seeded, independent bit-width perturbations."""
from random import Random
from pins import boot, sample, read, finish, assemble, number
from stream import burst
from arty_link import checksum

SEED = 0xB057
rng = Random(SEED)


def check(length, period, percent):
    data = rng.randbytes(length)
    programs,cfg = burst(length)
    boot(programs,cfg,24)
    incoming=bytearray([24]*20)
    bound=period*percent//100
    for k,x in enumerate(b'\x55'+data):
        for b in (0,*(x>>j & 1 for j in range(8)),1):
            drift=rng.randint(-bound,bound) if k else 0
            incoming.extend(bytes([8 | b<<4])*(period+drift))
    incoming.extend(bytes([24])*period*12)
    out=sample(incoming)
    prev=8
    payload=[]
    edges=[]
    for t,v in enumerate(out):
        assert not v&0x20040, (length,period,t,v)
        if not v&8 and v&0x800:
            if (prev^v)&2:
                edges.append((t,v&1))
        elif edges:
            assert len(edges)==16 and all(y[0]-x[0]==period//2 for x,y in zip(edges,edges[1:]))
            payload.append(number(b for _,b in edges[::2]))
            edges=[]
        prev=v
    assert not edges and bytes(payload)==data, (length, period, len(payload))
    finish()
    crc=checksum(data)
    assert read(7,2)==read(7,3)==crc
    print(length,period,percent,bound,hex(crc),len(incoming))


if __name__=='__main__':
    print(f'Verilator UART/SPI + two CRCs seed={SEED:#x}')
    sizes=[[len(assemble(p)) for p in burst(n)[0].values()] for n in range(1,257)]
    print('all lengths assemble, maximum words by lane:',list(map(max,zip(*sizes))))
    print('bytes cycles_per_bit jitter_percent max_width_change_clocks crc cycles')
    for n in (1,8,15,16,17,64,255,256):
        for t,j in ((60,0),(97,3),(120,5),(521,1)):
            check(n,t,j)
    for t in (1042,3125,6250):
        check(8,t,3)
    print('PASS 35 bursts')
