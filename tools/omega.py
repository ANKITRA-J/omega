"""Omega's canonical 16-bit ISA, assembler and SPI image builder."""
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
S = json.loads((ROOT/'spec/interval.yaml').read_text())
OPS, SYS, CMD = S['ops'], S['system'], S['commands']
def val(x, top, low=0):
    n = int(str(x), 0)
    if not low <= n <= top:
        raise ValueError(f'{n} outside {low}..{top}')
    return n

def encode(parts, labels, size):
    op, *a = parts
    def count(n):
        if len(a) != n:
            raise ValueError(f'{op} requires {n} arguments')
    def target(x, limit=255):
        return val(labels.get(x,x),min(size-1,limit))
    if op in SYS:
        count(0)
        return SYS[op]
    if op in ('store','load','save','readreg'):
        count(1)
        return 0xe000 | ['store','load','save','readreg'].index(op)<<3 | val(a[0],7)
    if op in ('adapt','scale'):
        count(1)
        return (0xe100 if op=='adapt' else 0xe200) | val(a[0],6 if op=='adapt' else 12)
    if op in ('call','late'):
        count(1)
        return (0xe300 if op=='call' else 0xe400) | target(a[0])
    if op == 'after':
        count(1)
        return 0xe500 | val(a[0],255)
    if op == 'word':
        count(1)
        return val(a[0],65535)
    if op=='seek':
        return encode(['wait']+a,labels,size) | 64
    if op not in OPS or op in ('sys','reg'):
        raise ValueError(f'unknown instruction {op}')
    base = OPS[op]<<12
    if op in ('pin','in','out'):
        delay = val(a.pop()[1:],64,1) if a and a[-1].startswith('@') else 1
        count(3 if op=='out' else 2)
        pin = val(a[0],15 if op=='in' else 13)
        if op=='pin':
            mode = S['pins'].index(a[1])
        else:
            mode = ['lsb','msb'].index(a[1]) + (2*['pp','od'].index(a[2]) if op=='out' else 0)
        return base | pin<<8 | mode<<6 | (delay-1)
    if op in ('imm','count','loop','jmp'):
        count(1)
        return base | (target(a[0]) if op in ('loop','jmp') else val(a[0],255,int(op=='count')))
    if op in ('if','wait'):
        count(3)
        return base | val(a[0],15)<<8 | val(a[1],1)<<7 | (target(a[2],127) if op=='if' else val(a[2],16,1))
    if op=='put':
        count(3)
        return base | val(a[0],3)<<10 | S['tokens'].index(a[1])<<7 | ['rx','tx'].index(a[2])<<6
    if op=='get':
        count(0)
        return base
    if op=='delay':
        count(1)
        return base | (val(a[0],4096,1)-1)
    if op=='tick':
        count(1)
        return base | (0 if a[0]=='p' else val(a[0],4095,1))
    if op=='codec':
        count(2)
        return base | S['codecs'].index(a[0])<<8 | val(a[1],15)
    raise ValueError(op)

def assemble(source):
    labels, rows = {}, []
    for no,raw in enumerate(source.splitlines(),1):
        s = raw.partition('#')[0].strip().lower()
        if ':' in s:
            key,s = map(str.strip,s.split(':',1))
            if key in labels or not re.fullmatch(r'[a-z_]\w*',key):
                raise ValueError(f'line {no}: bad label')
            labels[key] = len(rows)
        if s:
            rows.append((no,s.split()))
    if not 1 <= len(rows) <= S['depth']:
        raise ValueError('image must have 1..256 words')
    words = []
    for no,parts in rows:
        try:
            words.append(encode(parts,labels,len(rows)))
        except ValueError as exc:
            raise ValueError(f'line {no}: {exc}') from exc
    return words

def disassemble(word):
    word = val(word,65535)
    op = next(k for k,v in OPS.items() if v==word>>12)
    a,b,c = (word>>8)&15,(word>>6)&3,word&255
    s = f'word 0x{word:04x}'
    if not word>>12:
        s = next((k for k,v in SYS.items() if word==v),s)
    elif op in ('pin','out','in'):
        tags = S['pins'][b] if op=='pin' else ('msb' if b&1 else 'lsb')
        if op=='out':
            tags += ' od' if b&2 else ' pp'
        s = f'{op} {a} {tags} @{(word&63)+1}'
    elif op in ('imm','count','jmp','loop'):
        s = f'{op} {c}'
    elif op=='wait' and c&64:
        s = f'seek {a} {c>>7} {c&63}'
    elif op in ('if','wait'):
        s = f'{op} {a} {c>>7} {c&127}'
    elif op=='put':
        s = f"put {a>>2} {S['tokens'][(word>>7)&7]} "+('tx' if b&1 else 'rx')
    elif op=='get':
        s = 'get'
    elif op in ('delay','tick'):
        s = f'{op} '+('p' if word==0xd000 else str((word&4095)+int(op=='delay')))
    elif op=='reg':
        if a==0:
            s = ['store','load','save','readreg'][(word>>3)&3]+f' {word&7}'
        elif a<=5:
            s = ['','adapt','scale','call','late','after'][a]+f' {c}'
    elif op=='codec' and a<8:
        s = f"codec {S['codecs'][a]} {c}"
    try:
        if encode(s.split(),{},256) == word:
            return s
    except ValueError:
        pass
    return f'word 0x{word:04x}'

def frame(cmd,lane=0,addr=0,data=0):
    return (CMD[cmd]<<44)|(val(lane,3)<<42)|(val(addr,1023)<<32)|val(data,0xffffffff)

def crc32(words):
    c = 0xffffffff
    for w in words:
        for i in reversed(range(48)):
            feedback = ((c>>31)^(w>>i))&1
            c = (c<<1)&0xffffffff
            if feedback:
                c ^= 0x04c11db7
    return c

def pin(owner,mode,limit=0,minimum=0,turn=0):
    return val(owner,3) | ['in','od','pp'].index(mode)<<2 | val(limit,4095)<<4 | val(minimum,15)<<16 | val(turn,15)<<20

def image(programs,config):
    stream = [frame('cfg',*entry) for entry in config]
    mask = 0
    for lane,lines in sorted(programs.items()):
        mask |= 1<<lane
        words = assemble(lines)
        stream.extend(frame('code',lane,i,w) for i,w in enumerate(words))
    stream.extend([frame('seal',data=crc32(stream)),frame('run',data=mask)])
    return stream

def program(name):
    return (ROOT/'firmware'/(name+'.asm')).read_text()

def definitions():
    return '// Generated from spec/interval.yaml by tools/omega.py\n'+''.join(
        f"\x60define OM_{prefix}_{key.upper()} {bits}'h{value:x}\n"
        for group,prefix,bits in [('ops','OP',4),('system','SYS',12),('commands','HOST',4)]
        for key,value in S[group].items())

if __name__=='__main__':
    if sys.argv[1]=='--generate':
        (ROOT/'src/isa.vh').write_text(definitions())
    elif sys.argv[1]=='--check':
        if (ROOT/'src/isa.vh').read_text()!=definitions():
            sys.exit('Regenerate ISA definitions')
    else:
        for i,w in enumerate(assemble(Path(sys.argv[1]).read_text())):
            print(f'{i:02x} {w:04x}  {disassemble(w)}')
