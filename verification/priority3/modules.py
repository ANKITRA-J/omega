"""Generate deterministic bit and decision mutants plus independent wire stimuli."""
from collections import Counter
from io import StringIO
from random import Random
import re
import zlib

from fabric import vectors as fabric_vectors

# Per assignment width, including single elements of unpacked arrays.
ASSIGNMENTS = {
    'guard': {1:'drive oe', 4:'stable state', 12:'low_ticks'},
    'fabric': {2:'first rd wr', 3:'used', 32:'mem'},
    'codec': {1:'busy fault emit decoded stuffer nrzi prev second', 2:'action',
              3:'ones', 4:'dest', 8:'left tail', 32:'crc'},
    'host': {1:'valid bad old_cs old_sck', 6:'count', 32:'crc digest', 48:'tx packet'},
}
NETS = {
    'guard': {1:'overdue short_active short_idle od permitted expire runt turn veto freeze',
              4:'causes abort_mask'},
    'fabric': {1:'grants valid req granted', 32:'head'},
    'host': {1:'miso'},
    'codec': {},
}
# Exact replacements also exercise threshold boundaries and competition between requests.
DECISIONS = {
    'guard': [('low_ticks[p]>=r[15:4]', 'low_ticks[p]>r[15:4]'),
              ('stable[p]<r[19:16]', 'stable[p]<=r[19:16]'),
              ('stable[p]<r[23:20]', 'stable[p]<=r[23:20]'),
              ('policy_abort[j] ? 4\'d6', "bad ? 4'd6"),
              ('(p<8)', '(p<7)'), ('(p<8)', '(p<9)'),
              ('!(writes && act!=0)', '1'), ('mode==0 || mode==3','mode==0')],
    'fabric': [('used!=4','used!=3'), ('pop && valid','pop'),
               ('take!=give','take||give'), ('first!=q','first==q'),
               ('ahead1 || ahead2 || ahead3','ahead1 || ahead2'),
               ('first==prev2[1:0] || first==prev3[1:0]', 'first==prev3[1:0]'),
               ('g[4+d]|g[8+d]','g[4+d]')],
    'codec': [('left==1','left==2'), ('t1==0 || t2==0','t1==0 && t2==0'),
              ('command==3 || !bit_in','command==3 && !bit_in'),
              ('limit!=0 && ones==limit','ones==limit'), ('ones==limit','ones>limit'),
              ('insert && sample','insert && !sample'), ('reset || kill','reset'),
              ('else if(busy)', 'else if(busy && !issue)')],
    'host': [('count!=48','count!=47'), ('count!=48','count!=49'),
             ('count<49','count<48'), ('count<49','count<63'),
             ('sck && !old_sck','sck && old_sck'), ('!cs_n && old_cs','!cs_n && !old_cs'),
             ('packet[47:44]==1 || packet[47:44]==2','packet[47:44]==1'),
             ('packet[47:44]==5','packet[47:44]==4')],
}


def candidates(module, source):
    for table, pattern in (
            (ASSIGNMENTS, r'\b(\w+)(?:\[\w+\])?<=([^;]+);'),
            (NETS, r'\bassign (\w+)(?:\[[^\]]+\])?=([^;]+);')):
        widths = {s:w for w,names in table[module].items() for s in names.split()}
        seen = set()
        for match in re.finditer(pattern,source):
            name, rhs = match.groups()
            if name not in widths:
                raise ValueError(f'Unknown {module} assignment {match[0]}')
            seen.add(name)
            width = widths[name]
            for bit in range(width):
                edit = f"({rhs}) ^ {width}'h{1<<bit:x}"
                yield (*match.span(2), name, bit, '^', edit)
        if seen != set(widths):
            raise ValueError(f'Unmatched signals {seen ^ set(widths)}')
    for old, new in DECISIONS[module]:
        if source.count(old)!=1:
            raise ValueError(f'Expected a unique expression: {old}')
        pos = source.index(old)
        yield pos, pos+len(old), old, '', 'replace', new


def pack(*fields):
    value = 0
    for width, field in fields:
        if not 0 <= field < 1 << width:
            raise ValueError((width,field))
        value = (value << width) | field
    return value


def fabric():
    # Reuse the existing Python round-robin and four-deque oracle.
    f = StringIO()
    fabric_vectors(f,4096,0x44f1)
    for line in f.getvalue().splitlines()[1:]:
        rst,push,pop,dest,data,grant,valid,fill,heads = [int(x,16) for x in line.split()]
        mask = sum(0xffffffff<<(32*k) for k in range(4) if valid>>k & 1)
        yield (pack((1,rst),(4,push),(4,pop),(8,dest),(128,data)),
               pack((4,grant),(4,valid),(12,fill),(128,heads)), (0xfffff<<128)|mask)


def reverse(value, bits):
    return int(f'{value:0{bits}b}'[::-1],2)


def host():
    # Compute the digest by whole, accepted frames using a reflected CRC library.
    # The device uses a non-reflected serial recurrence.
    rng = Random(0x48ca)
    digest = 0xffffffff
    def row(cs, sck=0, bit=0, valid=0, bad=0, packet=0, miso=None):
        tx = pack((1,cs),(1,sck),(1,bit),(32,reply))
        value = pack((1,miso or 0),(1,valid),(1,bad),(48,packet),(32,digest))
        mask = pack((1,int(miso is not None)),(2,3),(48,(1<<48)-1 if valid else 0),(32,0xffffffff))
        return tx, value, mask

    sizes = [48, 0, 1, 47, 49, 96, 128] + list(range(2,47)) + [50,63,64,65]
    for group,n in enumerate(sizes):
        # A good write follows each truncated or oversized frame.
        for size, cmd in [(n,1), (48, (1,2,3,5)[group%4])]:
            reply = rng.getrandbits(32)
            word = (cmd<<44) | rng.getrandbits(44)
            response = (0x4f4d<<32) | reply
            yield row(1)
            yield row(0, miso=0)
            for i in range(size):
                bit = (word >> (47-i%48)) & 1
                value = response >> (47-i) & 1 if i<48 else 0
                yield row(0,0,bit,miso=value)
                yield row(0,1,bit,miso=value)
                if i%5==0:
                    yield row(0,1,bit,miso=value)
                yield row(0,0,bit)
            if size==48:
                if cmd in (1,2):
                    data = bytes(reverse(b,8) for b in word.to_bytes(6,'big'))
                    result = zlib.crc32(data, reverse(digest,32)^0xffffffff)
                    digest = reverse(result^0xffffffff,32)
                elif cmd==5:
                    digest = 0xffffffff
                yield row(1,valid=1,packet=word)
            else:
                yield row(1,bad=1)
            yield row(1)
    print('Host lengths',len(set(sizes)), 'frames',len(sizes)*2)


def codec():
    # Expected phase transitions are scheduled by absolute time rather than down-counters.
    rng = Random(0xc0de)
    t = ones = bit_out = marker = 0
    previous = level = 1
    transition = finish = -1
    tail_action = dest = 0
    crc = 0
    counts = Counter()

    def step(cmd=None, bit=0, limit=3, shape=0x03010205, kill=0, reset=0):
        nonlocal t, ones, bit_out, marker, previous, level, transition, finish, crc, tail_action, dest
        t += 1
        poly = rng.choice((0x04c11db7,0x80050000,0x07000000))
        seed, pad = rng.getrandbits(32), rng.randrange(14)
        # Drive the unrelated serial path to the complementary level.
        tx, rx = (1-bit, bit) if cmd in (4,6) else (bit, 1-bit)
        inputs = pack((1,reset),(1,kill),(1,int(cmd is not None)),(1,tx),(1,rx),
                      (3,cmd or 0),(4,pad),(32,poly),(32,seed),(32,shape),(3,limit))
        fault = emit = action = 0
        if reset or kill:
            finish = transition = -1
            previous = level = 1
            ones = bit_out = marker = 0
            if reset:
                crc = seed
        elif t <= finish:
            if t == transition:
                emit, action = 1, tail_action
        elif cmd is not None:
            counts[cmd] += 1
            marker = 0
            dest = pad
            if cmd==0:
                feedback = (crc>>31) != bit
                crc = ((crc*2)&0xffffffff) ^ (poly if feedback else 0)
            elif cmd==1:
                if not bit:
                    level = 1-level
                emit, action = 1,level
            elif cmd in (2,3):
                a,b = [(shape>>(16*bit+i))&255 for i in (0,8)]
                if not a or not b:
                    fault = 1
                else:
                    emit, action = 1, int(cmd==3 or not bit)
                    tail_action = int(cmd==2 and bit)
                    transition, finish = t+a, t+a+b
            elif cmd in (4,5):
                marker = int(limit>0 and ones==limit)
                if cmd==4:
                    bit_out, fault = bit, marker & bit
                else:
                    emit, action = 1, bit & (1-marker)
                ones = 0 if marker or not bit else (ones+1)%8
            elif cmd==6:
                bit_out = int(previous==bit)
                previous = bit
            else:
                crc = seed
                previous = level = 1
                ones = bit_out = 0
        value = pack((32,crc),(1,int(t<finish)),(1,fault),(1,emit),(4,dest if emit else 0),
                     (2,action),(1,bit_out),(1,marker))
        if reset or kill:
            # The module explicitly resets its output registers to destination 0, release.
            value |= 2 << 2
        return inputs, value, (1<<43)-1 if emit or kill or reset else ((1<<43)-1)^0xfc

    yield step(reset=1)
    # No RESET command in between. A stale run length would insert on this first bit.
    yield step(5,1,1)
    yield step(kill=1)
    yield step(4,1,1)
    yield step(4,1,1)
    yield step(kill=1)
    for cmd in (0,1,6,4,5):
        for limit in range(8):
            yield step(7)
            for bit in ([1]*10+[0,1,0,0,1,1,0]):
                yield step(cmd,bit,limit)
    for cmd in (2,3):
        for bit in (0,1):
            for a,b in [(0,1),(1,0),(1,1),(2,3),(128,255),(255,128)]:
                yield step(cmd,bit,shape=(a+256*b)<<(16*bit))
                for _ in range(a+b+1):
                    yield step(1,1)  # deliberately issue while busy
            yield step(cmd,bit)
            yield step(kill=1)
            yield step(0,bit)
    for _ in range(600):
        yield step(rng.randrange(8),rng.randrange(2),rng.randrange(8),kill=int(rng.randrange(23)==0))
    print('Accepted codec commands',dict(counts))


def prepare(module, work):
    if module=='guard':
        from guard import guard
        generator = guard
    else:
        generator = {'fabric':fabric, 'host':host, 'codec':codec}[module]
    rows = list(generator())
    with (work/'vectors.txt').open('w') as f:
        print(len(rows),file=f)
        for inputs,expected,mask in rows:
            print(f'{inputs:x} {expected:x} {mask:x}',file=f)
