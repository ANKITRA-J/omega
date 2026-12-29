"""Independent peer. Decode external strobes and P3 enables, never engine state."""
from binascii import crc_hqx
from collections import Counter

CELL = 48
FRAME = 56 * CELL
LEAD = 40


def stimulus(quotes):
    wire = bytearray(LEAD)
    for frame in quotes:
        for value in frame:
            for shift in range(7,-1,-1):
                level = 0x40 | (((value >> shift) & 1) << 4)
                wire.extend(bytes([level])*24 + bytes([level|32])*24)
    # Diagnostic trigger asserts halfway through the burst, at the next
    # frame boundary. E3 waits locally for an actual enabled response.
    mid = LEAD + FRAME*(len(quotes)//2)
    wire[mid:] = wire[mid:].translate(bytes(i|128 for i in range(256)))
    wire.extend(bytes(600))
    return bytes(wire)


def decide(q, slot):
    if crc_hqx(q, 0xffff):
        return "crc", None
    msg, seq, side, price, size = q[:5]
    if seq == (slot-1)%256:
        return "duplicate", None
    if seq != slot%256:
        return "gap", None
    if msg != 81:
        return "type", None
    if side > 1:
        return "side", None
    if price < 128 or price > 191:
        return "price", None
    if size+1 > 16:
        return "size", None
    if price > 159:
        return "quiet", None
    return ("order","cancel")[side], bytes([(0xa1,0xc1)[side],seq])


def input_frames(wire):
    # Sample only at the external P5 rising edges.
    starts = [i for i in range(1,len(wire)) if wire[i]&32 and not wire[i-1]&32]
    assert len(starts)%56==0 and all(i==LEAD+24+CELL*k for k,i in enumerate(starts))
    for index in range(0,len(starts),56):
        value = 0
        for i in starts[index:index+56]:
            value = (value<<1) | ((wire[i]>>4)&1)
        yield value.to_bytes(7,"big"), starts[index], starts[index+55]


def observe(samples):
    # No assumed latency. Reject partial cells, glitches and extra drives.
    start = None
    for i,word in enumerate(samples):
        assert not word & 0xf000, (i, "unexpected drive on input")
        if word & 0x800:
            if start is None:
                start = i
        elif start is not None:
            assert i-start == 80, ("width",start,i)
            payload = 0
            for k in range(start,i,5):
                cell = [int(bool(samples[t]&8)) for t in range(k,k+5)]
                assert len(set(cell))==1, ("unstable", k)
                payload = 2*payload+cell[0]
            yield start, payload.to_bytes(2,"big")
            start = None
    assert start is None


def verify(wire, samples):
    records = list(input_frames(wire))
    actual = {}
    for t,payload in observe(samples):
        # Reserve one complete frame period after each final strobe.
        idx = (t-records[0][2])//FRAME
        assert 0<=idx<len(records) and idx not in actual, ("unsolicited", t)
        actual[idx] = (t,payload)
    counts = Counter()
    rows = []
    for n,(q,first,last) in enumerate(records):
        kind, expect = decide(q,n)
        counts[kind]+=1
        t,got = actual.get(n,(None,None))
        assert expect==got, (n,kind,q.hex(),expect,got)
        rows.append([n,q.hex(),kind,first,last,t,got.hex() if got else "",t-last if got else None])
    return counts,rows
