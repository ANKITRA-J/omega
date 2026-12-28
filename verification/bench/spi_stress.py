"""A transaction is one CS assertion with eight full-duplex clocks."""
from pins import program, boot, rules, bits, sample, finish, read
import argparse
import random

SEED = 0x5e1


def run(count):
    gen = random.Random(SEED)
    boot({0:program('spi_target')}, rules(0,[2]), 8)
    previous = 0xa5
    widths = set()
    clocks = 0
    for start in range(0,count,500):
        pads = bytearray()
        checks = {}
        for _ in range(start, min(count,start+500)):
            byte = gen.randrange(256)
            half = gen.choice([10,12,15,20,30])
            widths.add(half)
            pads.extend([8]*15)
            checks[len(pads)-1] = 0
            for tx,rx in zip(bits(byte),bits(previous)):
                pads.extend([tx]*half)
                checks[len(pads)-1] = 0x400 | (rx<<2)
                pads.extend([tx|2]*half)
                checks[len(pads)-1] = 0x400 | (rx<<2)
            pads.extend([0]*12)
            previous = byte
        out = sample(pads)
        for k,want in checks.items():
            assert out[k]&0x2ffff == want, (start,k,hex(out[k]),want)
        clocks += len(pads)
        if (start+500)%10000==0:
            print('Passed',start+500,flush=True)
    sample([8]*16)
    finish(1)
    assert (read(1)>>8)&255 == previous
    print(f'PASS seed={SEED:#x} SPI target mode 0 transactions={count} bits_each_way={count*8} cycles={clocks} half_cycles={sorted(widths)}')
    # A truncated word with no more clock edges must time out and release MISO.
    boot({0:program('spi_target')}, rules(0,[2]), 8)
    out = sample(bytes(65600))
    assert out[20]&0x400 and out[-1]&0x2ff00==0x20000
    assert read()>>16==9
    print('PASS missing clock timeout, MISO released')


if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--count',type=int,default=1000)
    args=p.parse_args()
    assert args.count>0
    run(args.count)
