"""Cycle-coupled I2C target, UART source and SPI controller on a shared chip."""
import csv
from pins import ROOT, sample, boot, read, bits, number, send, frame
from multibus import workload


def run(period,data,fault,ack=True,save=False):
    boot(*workload(fault),idle=0xf8)
    uart=[1]*16
    for x in (85,data):
        for b in (0,*reversed(bits(x)),1):
            uart.extend([b]*period)
    # The independent controller clocks the target during the I2C address.
    spi=[8]*(len(uart)+230)
    reads=[]
    for byte in (0xc3,0x25,0x19):
        for b in bits(byte):
            spi.extend([b]*24)
            reads.append(len(spi)-1)
            spi.extend([b|2]*24)
        spi.extend([0]*16+[8]*90)
    spi.extend([8]*2100)
    uart.extend([1]*(len(spi)-len(uart)))
    records=[]
    previous=0xf8
    stretch=0
    clocks=0
    wire=[]
    active=False
    stops=0
    irq=None
    for t,(rx,ctrl) in enumerate(zip(uart,spi)):
        env=0xe0|(rx<<4)|ctrl
        if active and clocks in (9,18) and ack:
            env &= ~32
        if stretch:
            env &= ~64
            stretch-=1
        v=sample([env])[0]
        level=(v&(v>>8)&255)|(env&~(v>>8))
        assert not (v & (v>>8) & 0xe0)
        if not active and previous&32 and not level&32 and level&64:
            active=True
        elif active and not previous&32 and level&32 and previous&level&64:
            active=False
            stops+=1
        if active and previous&64 and not level&64:
            clocks+=1
            if clocks==4:
                stretch=230
        if active and not previous&64 and level&64:
            wire.append((t,level>>5&1))
        if irq is None and v&0x20000:
            assert fault and active and not ctrl&8 and v&0x400 and not v&0x8000
            irq=t
        previous=level
        records.append((level,v))
    assert stops==1 and not active and len(wire)==(19 if ack else 10), (stops,wire)
    assert number(b for t,b in wire[:8])==0xa4 and wire[8][1]==int(not ack)
    assert wire[3][0]-wire[2][0]>=290
    if ack:
        assert number(b for t,b in wire[9:17])==data and not wire[17][1]
    assert all(records[i][1]&0x400 for i in reads)
    reply=number(records[i][0]>>2&1 for i in reads)
    assert reply==0xa5c325,hex(reply)
    assert read(2,0)>>16==period
    status=read()
    assert status & ~128 == (0x20000055 if fault else 0x15),hex(status)
    if fault:
        assert irq is not None
        rec=read((read(5)-1)&511,cmd='trace')
        assert (rec>>28,rec>>26&3,rec>>18&255)==(2,3,4),hex(rec)
        print(f'period={period} data={data:02x} ACK={ack} SPI={reply:06x} irq={irq} trace={rec:08x}')
    if save:
        with (ROOT/'build/competition/concurrent.csv').open('w') as f:
            out=csv.writer(f,lineterminator='\n')
            out.writerow(['cycle','pads','drive','oe','irq'])
            for i,(level,v) in enumerate(records):
                if not i or (level,v)!=records[i-1] or i==len(records)-1:
                    out.writerow([i,level,v&255,v>>8&255,v>>17&1])
    send(frame('abort'))
    assert read()==0 and read(8)==0
    return [(level&127,v&0xfc7f7f) for level,v in records]


if __name__=='__main__':
    for i,period in enumerate((60,97,160,521)):
        for ack in (True,False):
            x=(0xb6+17*i)&255
            control=run(period,x,False,ack)
            vetoed=run(period,x,True,ack,save=period==97 and ack)
            assert control==vetoed
    print('PASS 8 matched pairs, P0..P6 every cycle, actual stretch, 3 SPI replies, host abort')
