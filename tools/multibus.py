"""Live UART to I2C plus an independent SPI target and a quarantined lane."""
from omega import program, pin, image, frame, assemble
from pathlib import Path
import argparse


def workload(fault):
    # P6 belongs to the I2C lane. Suppress the old framing-error pulse.
    source=program('autobaud')
    if source.count('bad: pin 6 high')!=1:
        raise ValueError('Autobaud template changed')
    rx=source.replace('bad: pin 6 high','bad: nop')
    probe='seek 5 0 16\nseek 6 0 16\nseek 3 0 16\npin 7 low @8\n'
    probe+=('pin 7 high' if fault else 'pin 7 z')+'\nhalt'
    code={0:rx,1:program('uart_i2c'),2:program('spi_target'),3:probe}
    cfg=[(0,32,7000<<16|12),(0,5,pin(1,'od')),(0,6,pin(1,'od')),
         (0,2,pin(2,'pp')),(0,7,pin(3,'od',32))]
    return code,cfg


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--fault',action='store_true')
    p.add_argument('--binary',type=Path)
    args=p.parse_args()
    code,cfg=workload(args.fault)
    for lane,src in code.items():
        print(f'E{lane} {len(assemble(src))}/256 words')
    if args.binary:
        words=[frame('abort')]+image(code,cfg)
        args.binary.write_bytes(b''.join(w.to_bytes(6,'big') for w in words))
