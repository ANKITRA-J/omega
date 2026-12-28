"""Compile a compressible minimum Ethernet frame to a single digital output.

The offline compiler calculates the FCS. A frame that cannot fit 256 words
is rejected. No link pulses, analog termination, MAC receive or physical PHY.
"""
from itertools import groupby
from zlib import crc32
from omega import assemble


def encode(payload):
    if len(payload)!=46:
        raise ValueError('Use a 46-byte test payload')
    data=bytes.fromhex('aaaaaaaaaaaa aaaaaaaaaa56 88b5')+payload
    frame=b'\x55'*7 + b'\xd5' + data + crc32(data).to_bytes(4,'little')
    levels=[]
    for x in frame:
        for i in range(8):
            bit=(x>>i)&1
            levels.extend((1-bit,bit))
    runs=[(v,3*sum(1 for _ in g)) for v,g in groupby(levels)]
    rows=['delay 16']
    i=0

    def emit(value,cycles):
        rows.append(f'pin 0 {("low","high")[value]} @{cycles}')

    while i<len(runs):
        v,n=runs[i]
        k=0
        while k<255 and runs[i+1+2*k:i+3+2*k]==[(1-v,6),(v,6)]:
            k+=1
        if k<4:
            emit(v,n)
            i+=1
            continue
        # Pay COUNT inside the leading pulse. For repeated pairs LOOP
        # supplies the final three clocks of the second half. The last
        # iteration falls through in one clock, so add a two-clock pad.
        emit(v,n-1)
        rows.extend([f'count {k}',f'pair{i}:'])
        emit(1-v,6)
        emit(v,3)
        rows.extend([f'loop pair{i}','delay 2'])
        i+=1+2*k
    rows.extend(['pin 0 z','halt'])
    src='\n'.join(rows)+'\n'
    assemble(src)
    return src
