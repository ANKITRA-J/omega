"""Protocol-aware pin peers. Independent checks of data, timing and rejection."""
from pins import boot, program, rules, sample, finish, bits, number


def ps2():
    for half in (1900,2400,2950):
        for x in (0,1,0x81,0xb6,0x55,0xff,0x1c,0xf0):
            for fail in ('', 'parity', 'stop', 'start'):
                boot({0:program('ps2_rx'),1:program('ps2_spi')},
                     rules(0,[6])+rules(1,[0,1,3]), 0x38)
                parity = 1 ^ (x.bit_count()&1) ^ (fail=='parity')
                frame = [int(fail=='start'),*reversed(bits(x)),parity,int(fail!='stop')]
                drive = bytearray([56]*20)
                for b in frame:
                    drive.extend([40 | b<<4]*half)
                    drive.extend([8 | b<<4]*half)
                drive.extend([56]*600)
                obs=sample(drive)
                edges=[]
                bad=False
                for i,v in enumerate(obs):
                    if (v & 0x4040)==0x4040:
                        bad=True
                    if i and (v^obs[i-1])&2:
                        assert v&0xb08==0xb00, (i,v)
                        edges.append((i,v&1))
                if fail:
                    # E1 waits for a byte. Inspect the bounded window before
                    # its queue watchdog. The host resets between fixtures.
                    assert not edges and bad, (half,x,fail)
                else:
                    assert not bad and len(edges)==16
                    assert number(b for _,b in edges[::2])==x
                    assert all(y[0]-z[0]==30 for z,y in zip(edges,edges[1:]))
                    finish()
    print('PASS PS/2 device input -> SPI mode 0: 24 good, 72 malformed suppressed; half cycles 1900/2400/2950, SPI half 30')


def i2c():
    # The controller actually waits for SCL to rise. DUT enable bits model
    # wired AND with external releases. No internal register access.
    def hold(pads,n):
        out=sample(bytes([pads])*n)
        assert all((v&0x2fcff)==0 for v in out), 'unexpected drive, high on OD or fault'
        return pads & ~(out[-1]>>8)
    def clock(sda):
        hold(sda,low)
        extra=0
        level=hold(sda|2,1)
        while not level&2:
            extra+=1
            assert extra<650
            level=hold(sda|2,1)
        if extra:
            stretched.append(extra)
        value=hold(sda|2,high)&1
        hold(sda,20)
        return value
    def write(x):
        for bit in bits(x):
            assert clock(bit)==bit
        return clock(1)
    for low,high in ((100,80),(320,280)):
        for x in (0,1,0x7e,0x81,0xdb,0xff):
            boot({0:program('i2c_target')},rules(0,[0,1],'od'),3)
            stretched=[]
            hold(2,high)
            assert write(0xa4)==0
            assert write(x)==0
            hold(1,low)
            assert hold(3,high)==3
            hold(2,high)
            assert write(0xa5)==0
            reply=number(clock(1) for _ in range(8))
            assert reply==x, (x,reply)
            assert clock(1)==1
            hold(0,low)
            hold(2,high)
            assert hold(3,high)==3
            finish()
            assert len(stretched)==1 and stretched[0]>200, stretched
        for address in (0x25,0x50,0x53):
            boot({0:program('i2c_target')},rules(0,[0,1],'od'),3)
            stretched=[]
            hold(2,high)
            assert write(address<<1)==1 and not stretched
            finish()
    print('PASS I2C target 0x52: 12 write/stretch/repeated START/read/NACK/STOP, 6 wrong-address NACK')


if __name__=='__main__':
    i2c()
    ps2()
