"""Finite transmitter examples. Each payload is compiled before loading."""
from wire import Schedule, PulseCode


def dshot600(value):
    if not 0<=value<2048:
        raise ValueError('Expected an 11-bit word')
    raw=value<<1  # no telemetry
    word=(raw<<4)|((raw ^ raw>>4 ^ raw>>8)&15)
    return PulseCode(38,75,100).encode([(word>>i)&1 for i in range(15,-1,-1)])


def wiegand26(data):
    if not 0<=data<1<<24:
        raise ValueError('Expected a 24-bit word')
    frame=[(data>>12).bit_count()%2]
    frame.extend((data>>i)&1 for i in range(23,-1,-1))
    frame.append(1^(data&4095).bit_count()%2)
    sched=Schedule({0:'od',1:'od'})
    for p in frame:
        sched.hold(p,0,6000)
        sched.hold(p,1,66000)
    return sched


def nec(addr,command):
    sched=Schedule({0:'pp'})
    sched.hold(0,1,540000)
    sched.hold(0,0,270000)
    for b in bytes([addr,255-addr,command,255-command]):
        for k in range(8):
            sched.hold(0,1,33750)
            sched.hold(0,0,101250 if b>>k&1 else 33750)
    sched.hold(0,1,33750)
    sched.hold(0,0,33750)
    return sched


def serial(sched,x,t,stops):
    sched.hold(0,0,t)
    for i in range(8):
        sched.hold(0,x>>i&1,t)
    sched.hold(0,1,t*stops)


def dmx(payload):
    sched=Schedule({0:'pp'})
    sched.hold(0,0,6000)
    sched.hold(0,1,900)
    for byte in b'\0'+bytes(payload):
        serial(sched,byte,240,2)
    return sched


def lin(identifier,payload):
    if not 0<=identifier<60 or len(payload) not in (2,4,8):
        raise ValueError('Only ordinary 2/4/8-byte frames')
    p0=(identifier&0x17).bit_count()&1
    p1=1-((identifier&0x3a).bit_count()&1)
    pid=identifier|(p0<<6)|(p1<<7)
    total=pid+sum(bytes(payload))
    while total>=256:
        total-=255
    sched=Schedule({0:'pp'})
    sched.hold(0,0,14*3125)
    sched.hold(0,1,2*3125)
    for b in bytes([85,pid])+bytes(payload)+bytes([255-total]):
        serial(sched,b,3125,1)
    return sched


def i2s(left,right):
    # One stereo frame at 48 kHz. P0 SD, P1 SCK, P2 WS.
    # Changes in WS lead by one clock. Split writes between falling/rising.
    payload=bytes.fromhex('00')+left.to_bytes(2,'big')+right.to_bytes(2,'big')
    stream=[int(c) for c in ''.join(f'{v:08b}' for v in payload)[-33:]]
    sched=Schedule({0:'pp',1:'pp',2:'pp'})
    for i,b in enumerate(stream):
        period=(i+1)*1250//32-i*1250//32
        sched.hold(1,0,2)
        sched.hold(2,int(16<=i<32),2)
        sched.hold(0,b,15)
        sched.hold(1,1,period-19)
    sched.hold(1,0,20)
    return sched


def dali(word):
    sched=Schedule({0:'pp'})
    sched.hold(0,1,50000)
    if not 0<=word<65536:
        raise ValueError('Expected 16-bit DALI forward frame')
    for c in '1'+format(word,'016b'):
        sched.hold(0,1-int(c),25000)
        sched.hold(0,int(c),25000)
    sched.hold(0,1,100000)
    return sched


def sent(status,digits):
    if len(digits)!=6 or not all(0<=v<16 for v in [status,*digits]):
        raise ValueError('Expected status and six data nibbles')
    crc=5
    for x in [*digits,0]:
        for _ in range(4):
            crc=((crc<<1)&15) ^ (13 if crc&8 else 0)
        crc ^= x
    t=180
    sched=Schedule({0:'pp'})
    for length in [56,12+status,*(12+x for x in digits),12+crc,56]:
        sched.hold(0,0,5*t)
        sched.hold(0,1,(length-5)*t)
    return sched


def can_base(identifier,payload,period=120):
    # One ideal, uncontested base data frame. TXD is recessive at ACK.
    if not 0<=identifier<2048 or len(payload)>8 or period not in (120,240,480):
        raise ValueError('Expected base data frame at 500/250/125 kbit/s')
    field='0'+format(identifier,'011b')+'000'+format(len(payload),'04b')
    field+=''.join(format(b,'08b') for b in bytes(payload))
    crc=0
    for ch in field:
        feedback=(crc>>14)^int(ch)
        crc=((crc<<1)&32767)^(0x4599 if feedback else 0)
    stuffed=''
    for ch in field+format(crc,'015b'):
        stuffed+=ch
        if stuffed.endswith(ch*5):
            stuffed+=str(1-int(ch))
    wire=stuffed+'1'*13  # CRC delimiter, ACK slot/delimiter, EOF, intermission
    sched=Schedule({0:'pp'})
    # Coalesce identical adjacent symbols before assembling.
    from itertools import groupby
    for ch,group in groupby(wire):
        sched.hold(0,int(ch),period*len(list(group)))
    return sched


def tdm4(channels):
    if len(channels)!=4:
        raise ValueError('Four slots expected')
    # P2 is a one-cycle frame pulse. First bit follows one clock later.
    sched=Schedule({0:'pp',1:'pp',2:'pp'})
    for i,bit in enumerate('0'+''.join(format(b,'08b') for b in bytes(channels))):
        sched.hold(1,0,2)
        sched.hold(2,int(i==0),2)
        sched.hold(0,int(bit),16)
        sched.hold(1,1,20)
    sched.hold(1,0,20)
    return sched


def usb_ls(payload=None):
    """Standalone ACK (None) or DATA0 samples. Two synchronized output lanes."""
    if payload is None:
        packet=bytes([0xd2])
    else:
        if len(payload)>8:
            raise ValueError('Expected up to eight bytes')
        crc=0xffff
        for x in payload:
            crc^=x
            for _ in range(8):
                crc=(crc>>1)^(0xa001 if crc&1 else 0)
        packet=bytes([0xc3])+bytes(payload)+(crc^0xffff).to_bytes(2,'little')
    # P0 D-, P1 D+. Only model digital symbols. J=01, K=10.
    level=1
    ones=0
    symbols=[1]*3
    for octet in b'\x80'+packet:
        for i in range(8):
            if octet>>i&1:
                ones+=1
            else:
                ones=0
                level^=3
            symbols.append(level)
            if ones==6:
                level^=3
                symbols.append(level)
                ones=0
    symbols.extend((0,0,1))
    result={}
    for lane in (0,1):
        result[lane]=Schedule({lane:'pp'})
        for symbol in symbols:
            result[lane].hold(lane,symbol>>lane&1,40)
    return result


def spdif(left,right):
    """First stereo frame of a block, 20-bit unsigned sample fields at 48 kHz."""
    levels=[]
    for x,preamble in ((left,0xe8),(right,0xe4)):
        if not 0<=x<1<<20:
            raise ValueError('Expected 20-bit field')
        previous=levels[-1] if levels else 0
        levels.extend(previous^int(c) for c in format(preamble,'08b'))
        # Four zero auxiliary bits. V/U/C clear. Even parity over slots 4..31.
        raw=(x<<4)|((x.bit_count()&1)<<27)
        for i in range(28):
            levels.append(1-levels[-1])
            levels.append(levels[-1]^(raw>>i&1))
    s=Schedule({0:'pp'})
    for i,level in enumerate(levels):
        s.hold(0,level,((i+1)*1250)//128-(i*1250)//128)
    return s


def rc6(address,command,toggle):
    # Mode 0 optical envelope. Mark=1, carrier generation is external.
    h=26667
    sched=Schedule({0:'pp'})
    sched.hold(0,1,6*h)
    sched.hold(0,0,2*h)
    if toggle not in (0,1):
        raise ValueError('Expected toggle bit')
    fields=[1,0,0,0,toggle]
    for byte in bytes([address,command]):
        fields.extend(byte>>i&1 for i in reversed(range(8)))
    for i,b in enumerate(fields):
        duration=h*2 if i==4 else h
        sched.hold(0,b,duration)
        sched.hold(0,1-b,duration)
    sched.hold(0,0,6*h)
    return sched
