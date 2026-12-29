"""Assemble the four programs and create a synthetic back-to-back feed."""
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/"tools"))
from omega import pin

# R0 holds the next slot, R4 its predecessor. P0 and P2 mirror shifted
# register bits to the local IF inputs. They never receive external help.
RX = """imm 255
store 4
seek 6 1 16
frame:
call octet
imm 0
store 1
store 2
load 0
store 3
load 4
store 5
count 8
seq:
load 3
out 0 msb pp
store 3
load 5
out 2 msb pp
store 5
seek 5 1 16
in 4 msb
if 4 1 one
if 12 0 zero_old
imm 1
store 1
zero_old: if 14 0 compared
imm 1
store 2
jmp compared
one: if 12 1 one_old
imm 1
store 1
one_old: if 14 1 compared
imm 1
store 2
compared: seek 5 0 16
loop seq
put 1 data rx
load 1
out 0 lsb pp
load 2
out 2 lsb pp
imm 0
if 12 0 tag
imm 1
if 14 0 tag
imm 2
tag: put 1 anomaly tx
load 0
store 4
pin 2 high
count 8
side:
seek 5 1 16
in 4 msb
save 6
readreg 7
out 0 lsb pp
if 14 0 keep
if 12 1 carry
pin 0 high
pin 2 low
jmp keep
carry: pin 0 low
keep: in 12 lsb
save 7
readreg 6
seek 5 0 16
loop side
put 1 data rx
readreg 7
save 0
call octet
call octet
call octet
call octet
jmp frame
octet: count 8
bit: seek 5 1 16
in 4 msb
seek 5 0 16
loop bit
put 1 data rx
ret"""


def risk():
    # Register slots contain type, sequence, tag, side, price, size-1.
    lines = ["frame: codec reset 0", "imm 0", "store 6"]
    for i in range(8):
        lines += ["get"]
        if i < 6:
            lines += ["store %d" % i]
        if i != 2:  # exclude the local sequence verdict from the wire CRC
            lines += ["call byte"]
    # The MSB-aligned CRC-16 resides in bits 31:16. After eight zero
    # inputs its lower byte reaches 31:24. Test both, MSB first.
    lines += ["pack", "call zero", "imm 0", "call byte", "pack", "call zero",
              "load 2", "call zero", "load 6", "out 1 lsb pp", "if 13 1 frame", "load 0"]
    for b in "01010001":
        lines += ["out 1 msb pp", "if 13 %d frame" % (1-int(b))]
    lines += ["load 3"] + ["out 1 msb pp", "if 13 1 frame"] * 7
    lines += ["out 1 msb pp", "load 4"]
    # Price collar 128..191. Within the collar only 128..159 qualify.
    for b in "100":
        lines += ["out 1 msb pp", "if 13 %d frame" % (1-int(b))]
    lines += ["load 5"] + ["out 1 msb pp", "if 13 1 frame"] * 4
    lines += ["load 1", "put 2 data tx", "load 3", "out 1 lsb pp",
              "imm 161", "if 13 0 order", "imm 193", "nop",
              "order: put 2 cmd tx", "jmp frame",
              "byte: count 8", "crc: codec crc 0", "loop crc", "ret",
              "zero: count 8", "test: out 1 msb pp", "if 13 1 discard",
              "loop test", "ret", "discard: imm 1", "store 6", "ret"]
    return "\n".join(lines)


def firmware(fault):
    # At this point the sequence token is already available. The command
    # token follows. The load takes the fifth clock of the last opcode bit.
    tx = ["reply: get", "store 0", "get"] + ["out 3 msb pp @5"]*7
    tx += ["out 3 msb pp @4", "load 0"] + ["out 3 msb pp @5"]*8 + ["pin 3 z","jmp reply"]
    offender = ["scale 8", "seek 7 1 16", "seek 15 1 16", "delay 2",
                "pin 3 low" if fault else "nop", "halt"]
    config = [(0, p, pin(owner, "pp")) for p,owner in enumerate((0,1,0,2))]
    config += [(0,40,5), (0,41,0x10210000), (0,42,0xffff0000)]
    return {0: RX, 1: risk(), 2: "\n".join(tx), 3: "\n".join(offender)}, config


def checksum(data):
    rem = 65535
    for byte in data:
        rem ^= byte << 8
        for _ in range(8):
            rem = ((rem << 1) ^ (0x1021 if rem & 0x8000 else 0)) & 65535
    return rem


def quotes(seed, n):
    rng = random.Random(seed)
    kinds = ["order","cancel","quiet","crc","gap","duplicate","type","side","price","size"]
    # Balance all classes, then randomize their order within each block.
    for i in range(n):
        if i % 10 == 0:
            rng.shuffle(kinds)
        kind = kinds[i%10]
        seq = (i + {"duplicate":-1,"gap":1}.get(kind,0)) % 256
        side = {"order":0,"cancel":1,"side":rng.randrange(2,256)}.get(kind, rng.randrange(2))
        price = rng.randrange(128,160)
        if kind == "quiet":
            price = rng.randrange(160,192)
        if kind == "price":
            price = rng.choice((127,192,255,0))
        size = rng.randrange(16,256) if kind=="size" else rng.randrange(16)
        body = bytes([0x50 if kind=="type" else 0x51,seq,side,price,size])
        crc = checksum(body) ^ (1 << rng.randrange(16) if kind=="crc" else 0)
        yield body + crc.to_bytes(2,"big")
