"""Pin-only tests. Load, configure and interrogate Omega entirely via SPI."""
from pathlib import Path
import sys, os
import cocotb
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge, Timer
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from omega import program,frame,pin,image,crc32
from demo import demo

class Board:
    def __init__(self,d):
        self.d=d
        self.external=0
    @property
    def oe(self):
        return int(self.d.uio_oe.value)
    @property
    def drive(self):
        return int(self.d.uio_out.value)
    @property
    def irq(self):
        return int(self.d.uo_out.value)>>1&1
    async def tick(self,n=1):
        for _ in range(n):
            await FallingEdge(self.d.clk)
    async def send(self,word,bits=48):
        result=0
        for i in reversed(range(bits)):
            m=self.external|((word>>i&1)<<2)
            self.d.ui_in.value=m
            await Timer(60,unit='ns')
            result=result<<1 | (int(self.d.uo_out.value)&1)
            self.d.ui_in.value=m|2
            await Timer(60,unit='ns')
        self.d.ui_in.value=self.external
        await Timer(60,unit='ns')
        self.d.ui_in.value=self.external|1
        await Timer(100,unit='ns')
        return result & 0xffffffff
    async def read(self,index=0,lane=0,cmd='read'):
        await self.send(frame(cmd,lane,index))
        return await self.send(0)
    async def load(self,programs,config):
        for w in image(programs,config):
            await self.send(w)
        await self.tick()
    async def abort(self):
        await self.send(frame('abort'))
        assert self.oe==0 and self.irq==0

async def setup(d,pins=0):
    b=Board(d)
    d.ena.value=1
    d.ui_in.value=1
    d.uio_in.value=pins
    d.rst_n.value=0
    cocotb.start_soon(Clock(d.clk,20,unit='ns').start(start_high=False))
    await b.tick(5)
    d.rst_n.value=1
    await b.tick(6)
    return b

@cocotb.test()
async def boot(dut):
    b=await setup(dut)
    assert await b.read()==0
    words=image({0:'pin 0 high @32\nhalt'},[(0,0,pin(0,'pp'))])
    for w in words[:-2]:
        await b.send(w)
    assert await b.read(6)==crc32(words[:-2])
    await b.send(words[-2]^1)
    await b.send(words[-1])
    assert b.irq and not b.oe and await b.read() & 0x20
    await b.abort()
    await b.send(frame('code',0,1,1))
    assert b.irq
    await b.abort()
    await b.send(0,47)
    assert b.irq
    await b.abort()
    await b.load({0:'pin 0 high @32\nhalt'},[(0,0,pin(0,'pp'))])
    await b.tick(8)
    assert b.oe==b.drive==1 and not b.irq
    await b.tick(40)
    assert b.oe==0
    assert await b.read()==16

@cocotb.test()
async def bridge(dut):
    b=await setup(dut)
    # Two lanes form an interval bridge, one runs an unrelated waveform,
    # one drives an ordinary UART. Inputs vary without a host transaction.
    await b.load({0:program('measure'),1:program('relay'),2:program('blink'),3:program('uart')},
                 [(0,0,pin(3,'pp')),(0,3,pin(1,'pp')),(0,5,pin(2,'pp')),(1,32,(200<<16)|10)])
    periods=[100,132,80,164,120,100,148,90]
    edges=[20]
    for t in periods: edges.append(edges[-1]+t)
    high_at=None
    widths=[]; blink=[]; last=0
    trace=[]
    for t in range(edges[-1]+150):
        dut.uio_in.value=4 if any(e<=t<e+13 for e in edges) else 0
        await b.tick()
        level=b.drive & b.oe
        assert not b.irq, f'unexpected bridge fault at {t}'
        if (level^last)&32: blink.append(t)
        if (level^last)&8:
            if level&8: high_at=t
            else: widths.append(t-high_at)
        if level!=last or t in edges: trace.append((t,int(dut.uio_in.value),level,b.oe))
        last=level
    assert widths==[p//2 for p in periods], f'interval relay {widths}'
    assert len(blink)>35 and all(y-x==24 for x,y in zip(blink,blink[1:])),blink
    if os.getenv('OMEGA_OUT'):
        (Path(os.environ['OMEGA_OUT'])/'bridge.csv').write_text('cycle,inputs,outputs,enables\n'+
            ''.join(','.join(map(str,r))+'\n' for r in trace))
    assert await b.read(3,1)==(max(periods)<<16)|min(periods)

@cocotb.test()
async def veto(dut):
    b=await setup(dut)
    await b.load({0:program('forbidden'),1:program('blink')},[(0,0,pin(0,'od',32)),(0,5,pin(1,'pp'))])
    edges=[]; last=0
    for t in range(180):
        await b.tick()
        assert not (b.oe&b.drive&1),'active high on open drain'
        if b.irq: assert not (b.oe&1)
        if (last^b.drive)&32: edges.append(t)
        last=b.drive
    assert len(edges)>=6 and all(y-x==24 for x,y in zip(edges,edges[1:]))
    assert b.irq
    status=await b.read()
    assert status>>16==2 and status&15==2
    ptr=await b.read(5)&511
    record=await b.read((ptr-1)&511,cmd='trace')
    assert record>>28==2 and (record>>18&255)==1,hex(record)
    await b.abort()
    await b.load({0:program('stuck')},[(0,0,pin(0,'od',12))])
    n=0
    for _ in range(28):
        await b.tick()
        n+=b.oe&1
    assert n==12, n
    assert (await b.read())>>16==3

@cocotb.test()
async def uart(dut):
    b=await setup(dut)
    await b.load({0:program('uart')},[(0,0,pin(0,'pp'))])
    for _ in range(550):
        await b.tick()
        if b.oe==1 and b.drive==0: break
    else: raise AssertionError('start bit missing')
    for bit in [0]+[(0xa6>>i)&1 for i in range(8)]+[1]:
        for i in range(521):
            assert b.oe==1 and b.drive==bit, f'UART bit {bit} offset {i}'
            await b.tick()
    assert not b.irq

@cocotb.test()
async def spi_modes(dut):
    b=await setup(dut)
    for mode in range(4):
        idle,phase=divmod(mode,2)
        await b.load({0:program(f'spi{mode}')},[(0,p,pin(0,'pp')) for p in [0,1,3]])
        payload=0x95
        select=False
        edges=[]; bits=[]
        for t in range(330):
            await b.tick()
            cs,sck=(b.drive>>3)&1,(b.drive>>1)&1
            if b.oe&8 and not cs:
                if not select:
                    select=True
                    last=idle
                    dut.uio_in.value=(payload>>7)<<2
                assert b.oe&0xb==0xb and not b.oe&4
                if last!=sck:
                    edges.append(t)
                    if (sck!=idle)!=bool(phase):
                        bits.append(b.drive&1)
                    elif len(bits)<8:
                        dut.uio_in.value=((payload>>(7-len(bits)))&1)<<2
                    last=sck
            elif select:
                assert cs
                break
        assert len(edges)==16 and all(y-x==15 for x,y in zip(edges,edges[1:])), edges
        assert bits==[int(x) for x in f'{0xa6:08b}'],bits
        assert await b.read(1)&255==payload and not b.irq
        await b.abort()

@cocotb.test()
async def adaptive_spi(dut):
    b=await setup(dut,16)
    await b.load(*demo('bridge'))
    await b.tick(16)
    frames=[(521,0xa6),(480,0),(625,0x7b),(105,0x81),(1042,0x5d),(6250,0x33),(64,0xe1)]
    history=[]
    for period,value in frames:
        for byte in (0x55,value):
            for bit in [0]+[(byte>>i)&1 for i in range(8)]+[1]:
                dut.uio_in.value=bit<<4
                await Timer(period*20,unit='ns')
        bits=[]; edges=[]
        old=0
        for t in range(period*9):
            await b.tick()
            assert not b.irq and not (b.drive&64),f'fault at period {period}, t={t}'
            sck=b.drive&2
            if not (b.drive&8) and sck!=old:
                edges.append(t)
                if sck: bits.append(b.drive&1)
            if b.drive&8 and bits: break
            old=sck
        assert bits==list(map(int,f'{value:08b}')), (period,bits,edges)
        assert len(edges)==16 and all(y-x==period//2 for x,y in zip(edges,edges[1:])),edges
        history.append((period,value,edges[1]-edges[0]))
    if os.getenv('OMEGA_OUT'):
        (Path(os.environ['OMEGA_OUT'])/'adaptive.csv').write_text('uart_cycles,byte,spi_half_cycles\n'+
            ''.join(','.join(map(str,r))+'\n' for r in history))
    # A training pulse below the configured envelope must never select SPI.
    dut.uio_in.value=0
    for t in range(100):
        if t==15: dut.uio_in.value=16
        await b.tick()
        assert b.drive&8
    assert b.irq and ((await b.read())>>16&15)==13

@cocotb.test()
async def i2c(dut):
    b=await setup(dut,3)
    for nack in (False,True):
        dut.uio_in.value=3
        await b.load({0:program('i2c')},[(0,0,pin(0,'od')),(0,1,pin(0,'od'))])
        sda=scl=1
        bits=[]; edges=[]
        started=False; stretched=False; stopped=False; left=0
        for t in range(3400):
            await b.tick()
            assert not b.irq and not (b.drive & b.oe & 3)
            if len(bits)==4 and not stretched and not scl and not b.oe&2:
                left=37
                stretched=True
            new_scl=int(not(b.oe&2 or left))
            if left: left-=1
            if scl and not new_scl:
                ack=len(bits) in (8,17) and not nack
            elif not started: ack=False
            new_sda=int(not(b.oe&1 or ack))
            if scl and new_scl and sda!=new_sda:
                if new_sda:
                    stopped=True;break
                assert not started
                started=True
            if started and new_scl and not scl:
                bits.append(new_sda);edges.append(t)
            scl,sda=new_scl,new_sda
            dut.uio_in.value=(scl<<1)|sda
        expected=list(map(int,'10100100'))+[int(nack)]
        if not nack: expected+=list(map(int,'01101101'))+[0]
        assert started and stopped and bits==expected+[0],bits
        assert stretched and edges[4]-edges[3]==edges[2]-edges[1]+37
        assert min(y-x for x,y in zip(edges,edges[1:]))>=150
        await b.abort()

@cocotb.test()
async def protections(dut):
    b=await setup(dut)
    cases=[
        ('pin 0 high',pin(1,'pp'),1,[]),
        ('pin 0 high',pin(0,'in'),1,[]),
        ('pin 0 low\npin 0 high',pin(0,'pp',minimum=5),4,[]),
        ('pin 0 low\npin 0 z\npin 0 high',pin(0,'pp',turn=3),5,[]),
        ('pin 0 high @20',pin(0,'pp'),6,[(0,16,0x81000101)]),
        ('jmp 0',pin(0,'pp'),0,[]),
        ('word 0xffff',pin(0,'pp'),8,[]),
        ('wait 0 1 4',pin(0,'pp'),9,[]),
        ('anchor\ndelay 20\ntick 8',pin(0,'pp'),10,[]),
        ('nop',pin(0,'pp'),7,[])]
    for src,rule,cause,extra in cases:
        await b.load({0:src},[(0,0,rule)]+extra)
        await b.tick(32)
        assert b.oe==0
        status=await b.read()
        assert status>>16==cause,(src,hex(status))
        await b.abort()
    await b.load({0:'pin 0 high\nloop1: jmp loop1'},[(0,0,pin(0,'pp'))])
    await b.tick(8)
    assert b.oe==1
    await b.send(frame('cfg',0,0,0))
    assert b.irq and b.oe==1
    dut.ui_in.value=9
    await b.tick(4)
    assert b.oe==0

@cocotb.test()
async def codec(dut):
    b=await setup(dut)
    await b.load({0:program('crc'),1:program('led')},
        [(0,0,pin(1,'pp')),(0,40,4),(1,40,5),(1,43,0x23263514)])
    high=[]; widths=[]; prev=0
    for t in range(1850):
        await b.tick()
        assert not b.irq
        v=b.oe&b.drive&1
        if v>prev: high.append(t)
        if v<prev: widths.append(t-high[-1])
        prev=v
    expected=[38 if int(x) else 20 for x in f'{0x96e105:024b}']
    assert widths==expected, widths
    assert all(y-x==75 for x,y in zip(high,high[1:])),high
    assert await b.read(7,0)==0x0376e6e7

@cocotb.test()
async def presence(dut):
    b=await setup(dut,1)
    await b.load({0:program('onewire')},[(0,0,pin(0,'od'))])
    await b.tick(8)
    assert b.oe==1 and not b.drive
    await Timer(28780*20,unit='ns')
    assert b.oe==1
    for t in range(70):
        await b.tick()
        if not b.oe: break
    assert not b.oe and t<69
    await Timer(1800*20,unit='ns')
    dut.uio_in.value=0
    await Timer(6300*20,unit='ns')
    dut.uio_in.value=1
    await Timer(22000*20,unit='ns')
    assert not b.irq and not b.oe and await b.read(1)&255==0

@cocotb.test()
async def live_fault(dut):
    """Inject a hostile fourth lane half way through a three-lane transfer."""
    import zlib
    b=await setup(dut,16)
    await b.load(*demo('audit'))
    records=[]
    clk=0
    async def pulse(level,trigger=False):
        nonlocal clk
        v=(level<<4)|(int(trigger)<<7)
        dut.uio_in.value=v
        await b.tick()
        records.append((clk,v,b.drive,b.oe,b.irq))
        clk+=1
    messages=[(160,0xb6),(128,0x4a),(153,0xd3),(122,0x81)]
    for _ in range(18): await pulse(1)
    for index,(period,value) in enumerate(messages):
        for byte in (0x55,value):
            for bit in [0]+[(byte>>k)&1 for k in range(8)]+[1]:
                for _ in range(period): await pulse(bit)
        bits=[]; edges=[]; last=0
        for t in range(9*period):
            await pulse(1,index==1 and period<=t<period+12)
            if not b.drive&8:
                if (b.drive&2)!=last:
                    edges.append(t)
                    if b.drive&2: bits.append(b.drive&1)
                last=b.drive&2
            elif bits: break
        assert len(edges)==16 and all(y-x==period//2 for x,y in zip(edges,edges[1:])),(edges,index)
        assert bits==list(map(int,f'{value:08b}')),bits
        assert b.irq==(index>=1)
    assert not any(o&e&4 for _,_,o,e,_ in records)
    assert sum(bool(e&4) for _,_,_,e,_ in records)==6
    fault=next(t for t,_,_,_,irq in records if irq)
    assert records[fault-1][3]&4 and not records[fault][3]&4
    assert not records[fault][2]&8
    status=await b.read()
    assert status>>16==0x2000 and status&0x4f==0x47,hex(status)
    ptr=await b.read(5)&511
    rec=await b.read((ptr-1)&511,cmd='trace')
    assert (rec>>28,rec>>26&3,rec>>18&255)==(2,3,2),hex(rec)
    def reflect(x,n): return int(f'{x:0{n}b}'[::-1],2)
    stream=bytes(reflect(v,8) for _,v in messages)
    expected=reflect(zlib.crc32(stream)^0xffffffff,32)
    assert await b.read(7,2)==expected
    if os.getenv('OMEGA_OUT'):
        path=Path(os.environ['OMEGA_OUT'])/'audit.csv'
        path.write_text('t,input,drive,oe,irq\n'+''.join(','.join(map(str,r))+'\n' for r in records))

@cocotb.test()
async def boundaries(dut):
    b=await setup(dut)
    # Four simultaneous producers compete for queue three. Verify data order
    # through four reads with no internal access. E3 produces as well.
    send=lambda k:f'imm {k+1}\nput 3 data tx\n'
    await b.load({0:send(0)+'halt',1:send(1)+'halt',2:send(2)+'halt',
                  3:send(3)+'count 4\na: get\n'+('out 6 lsb pp @4\n'*3)+'loop a\nhalt'},
                 [(0,6,pin(3,'pp'))])
    seen=[]
    for _ in range(100):
        await b.tick()
        if b.oe&64: seen.append(b.drive>>6&1)
    # Three four-cycle bits. A taken LOOP and the next GET add four cycles.
    result=[sum(seen[pos+4*i]<<i for i in range(3)) for pos in range(0,64,16)]
    assert result==[1,2,3,4],result
    assert not b.irq and await b.read(4,3)>>16==0
    await b.abort()
    # 256 words allowed, executed once each. Fallthrough must fault, never wrap.
    await b.load({0:'jmp 255\n'+'nop\n'*254+'imm 0xbc'},[])
    await b.tick(16)
    assert await b.read()>>16==7 and (await b.read(1)>>8&255)==0xbc
    await b.abort()
    await b.load({0:'call 0'},[])
    await b.tick(40)
    assert await b.read()>>16==8

@cocotb.test()
async def burst(dut):
    """One training byte, eight uninterrupted octets, input and pad CRCs."""
    import zlib
    b=await setup(dut,24)
    data=bytes([0x00,0xff,0x55,0xaa,0x81,0x01,0xfd,0x73])
    def checksum(payload):
        reverse=lambda v,w: int(f'{v:0{w}b}'[::-1],2)
        return reverse(zlib.crc32(bytes(reverse(x,8) for x in payload))^0xffffffff,32)
    results=[]
    vectors=[(64,None),(97,19)]
    if os.getenv('OMEGA_SWEEP')=='1':
        # Exercise every transmitted bit independently at both even and odd
        # half-divisions, then stress the low-rate timeout boundary.
        vectors=[(64+i,i) for i in range(64)]
        vectors.extend((t,None) for t in (48,49,64,97,123,521,1042,6250))
    for period,flip in vectors:
        dut.uio_in.value=24
        await b.load(*demo('burst'))
        uart=[1]*20
        for i,byte in enumerate(b'\x55'+data):
            for j,bit in enumerate([0]+[(byte>>k)&1 for k in range(8)]+[1]):
                # Preserve the training pulse. Jitter payload edge timing by one clock.
                jitter=0 if i==0 else (1 if j%2==0 else -1)
                uart.extend([bit]*(period+jitter))
        uart.extend([1]*(period*10))
        observed=[]; edges=[]; old=8; selected=0; sampling=False
        for t,bit in enumerate(uart):
            level=(b.drive&b.oe) | (8&~b.oe)
            # Feed registered outputs back to physical pad inputs, with a single
            # data bit inverted on the return path in the second experiment.
            pad=level
            if (level&8)==0 and (old&8): selected+=1
            if level&8:
                if not old&8:
                    assert len(edges)==16 and all(y-x==period//2 for x,y in zip(edges,edges[1:]))
                    edges=[]
                sampling=False
            elif (level^old)&2:
                edges.append(t)
                sampling=bool(level&2 and len(observed)==flip)
                if level&2: observed.append(level&1)
            if sampling: pad^=1
            dut.uio_in.value=pad|(bit<<4)
            old=level
            await b.tick()
            assert not b.irq and not b.drive&64,(t,b.drive,b.irq)
        assert selected==8 and not edges and b.oe==0
        assert observed==[int(x) for byte in data for x in f'{byte:08b}']
        assert (await b.read())&0xffff000f==0
        a=await b.read(7,2)
        z=await b.read(7,3)
        expected=bytearray(data)
        if flip is not None: expected[flip//8]^=128>>(flip%8)
        assert a==checksum(data) and z==checksum(expected),(hex(a),hex(z))
        assert (a==z)==(flip is None),(period,flip)
        results.append(f'{period},{flip},{a:08x},{z:08x}\n')
        await b.abort()
    if os.getenv('OMEGA_OUT'):
        (Path(os.environ['OMEGA_OUT'])/'burst.csv').write_text(
            'uart_cycles,flipped_bit,input_crc,pad_crc\n'+''.join(results))
