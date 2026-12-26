"""Create a binary boot stream or an annotated 48-bit frame list."""
import argparse
from pathlib import Path
from omega import frame,image,pin,program

def bridge(audit=False):
    rx=program('autobaud')
    programs={0:rx,1:program('auto_spi')}
    config=[(0,p,pin(1,'pp')) for p in (0,1,3)]
    config+=[(0,6,pin(0,'pp')),(0,32,7000<<16|12),(1,32,3500<<16|12)]
    if audit:
        # Fan out the received byte to two queues. The SPI transfer runs
        # concurrently with the CRC and the deliberately faulty fourth lane.
        programs[0]=rx.replace('put 1 data rx','put 1 data rx\nput 2 data rx')
        programs.update({2:program('audit'),3:program('inject')})
        config+=[(0,2,pin(3,'od',32)),(0,40,6)]
    else:
        programs[2]=program('blink')
        config.append((0,5,pin(2,'pp')))
    return programs,config

def demo(name):
    if name=='burst':
        engines={i:program('burst_'+name) for i,name in enumerate(('rx','spi','crc','monitor'))}
        config=[(0,p,pin(1,'pp')) for p in (0,1,3)]
        config+=[(0,6,pin(0,'pp')),(0,32,7000<<16|24),(1,32,3500<<16|24),
                 (0,40,6),(1,40,7)]
        return engines,config
    if name=='uart':
        return {0:program('uart')},[(0,0,pin(0,'pp'))]
    return bridge(name=='audit')

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('demo',choices=['uart','bridge','audit','burst'])
    ap.add_argument('--binary',type=Path)
    a=ap.parse_args()
    words=[frame('abort')]+image(*demo(a.demo))
    if a.binary:
        a.binary.write_bytes(b''.join(w.to_bytes(6,'big') for w in words))
    else:
        for word in words:
            print(f'{word:012x}')
