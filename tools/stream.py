"""Produce an Omega host image for a bounded UART-to-SPI burst, without RTL changes."""
from pathlib import Path
from argparse import ArgumentParser
from demo import demo
from omega import assemble, frame, image


def burst(length):
    if not 1 <= length <= 256:
        raise ValueError('Choose a payload length from 1 to 256')
    programs, config = demo('burst')
    # All four octet routines use the single loop counter. A second level
    # of calls avoids clobbering it, including for exactly 256 octets.
    blocks, tail = divmod(length,16)
    sequence = 'call block\n'*blocks + 'call octet\n'*tail + 'halt\n'
    if blocks:
        sequence += 'block:\n' + 'call octet\n'*16 + 'ret\n'
    marker = 'call octet\n'*8 + 'halt\n'
    for lane, source in programs.items():
        if source.count(marker)!=1:
            raise ValueError(f'Unexpected burst template on lane {lane}')
        programs[lane]=source.replace(marker,sequence)
        assemble(programs[lane])
    return programs, config


if __name__=='__main__':
    p=ArgumentParser(description=__doc__)
    p.add_argument('length',type=int)
    p.add_argument('--binary',type=Path)
    a=p.parse_args()
    programs,cfg=burst(a.length)
    for lane,src in programs.items():
        print(f'E{lane} {len(assemble(src))}/256 words')
    words=[frame('abort')]+image(programs,cfg)
    print(len(words),'48-bit host frames')
    if a.binary:
        a.binary.write_bytes(b''.join(w.to_bytes(6,'big') for w in words))
