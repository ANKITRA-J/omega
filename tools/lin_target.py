"""Generate one autonomous, single-ID LIN responder for a digital open-drain fixture."""
from omega import pin, assemble, image, frame
from pathlib import Path
import argparse


def responder(identifier,data):
    if identifier not in range(60) or len(data) not in (2,4,8):
        raise ValueError('Choose an ordinary ID and 2, 4 or 8 response bytes')
    pid=identifier | ((identifier & 0x17).bit_count()%2)<<6 | (1^(identifier & 0x3a).bit_count()%2)<<7
    total=pid
    for x in bytes(data):
        total+=x
        total=(total&255)+(total>>8)
    # P0 is sampled on the receive path of the synthetic wired-AND bus.
    # Require a long low (roughly 35k clocks), then measure the SYNC start.
    rows=['scale 9','wait 0 0 16','wait 0 1 16','after 70','late sync',
          'jmp bad','sync: scale 0','wait 0 0 16','wait 0 1 16',
          'anchor','adapt 1','reject','tick p','if 0 0 bad','adapt 0','reject']
    for n in range(1,8):
        rows.extend(['tick p',f'if 0 {n%2} bad'])
    rows+=['tick p','if 0 0 bad','seek 0 0 16','anchor',
           'adapt 1','reject','tick p','if 0 1 bad','adapt 0','reject']
    for i in range(8):
        rows.extend(['tick p',f'if 0 {1-((pid>>i)&1)} bad'])
    rows+=['tick p','if 0 0 bad','tick p']
    for x in bytes(data)+bytes([255-total]):
        rows.extend([f'imm {x}','call send'])
    rows+=['tick p','halt','bad: pin 6 high @48','halt',
           'send: count 8','tick p','pin 0 low','bit: tick p','out 0 lsb od',
           'loop bit','tick p','pin 0 z','ret']
    src='\n'.join(rows)+'\n'
    assemble(src)
    return {0:src},[(0,0,pin(0,'od')),(0,6,pin(0,'pp')),(0,32,(6500<<16)|1500)]


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('id',type=lambda x:int(x,0))
    p.add_argument('hexbytes')
    p.add_argument('--binary',type=Path)
    a=p.parse_args()
    code,cfg=responder(a.id,bytes.fromhex(a.hexbytes))
    print(code[0],end='')
    if a.binary:
        a.binary.write_bytes(b''.join(w.to_bytes(6,'big') for w in [frame('abort')]+image(code,cfg)))
