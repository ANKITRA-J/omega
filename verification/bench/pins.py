"""Cycle-level ASIC pin I/O. Load only through the same 48-bit host link as silicon."""
from ctypes import CDLL, c_uint8, c_uint32, c_uint64, c_int, c_char_p, POINTER
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'tools'))
from omega import assemble, frame, image, pin, program

if not __debug__:
    raise RuntimeError('Verification requires Python assertions')
lib = CDLL(str(ROOT/'build/competition/omega.so'))
lib.omega_reset.argtypes = [c_uint8]
lib.omega_reset.restype = None
lib.omega_frame.argtypes = [c_uint64]
lib.omega_frame.restype = c_uint64
lib.omega_sample.argtypes = [c_char_p, POINTER(c_uint32), c_int]
lib.omega_sample.restype = None


def send(word):
    reply = lib.omega_frame(word)
    assert reply >> 32 == 0x4f4d, hex(reply)
    return reply & 0xffffffff


def read(addr=0, lane=0, cmd='read'):
    send(frame(cmd, lane, addr))
    return send(0)


def boot(programs, config=(), idle=0):
    stream = image(programs, config)
    lib.omega_reset(idle)
    for word in stream:
        send(word)


def sample(pads):
    """Post-edge snapshots, bits 0:7 drive, 8:15 enable, 16:23 dedicated outputs."""
    pads = bytes(pads)
    result = (c_uint32 * len(pads))()
    lib.omega_sample(pads, result, len(pads))
    return result


def finish(running=0):
    status = read()
    # Ignore trace wrap only.
    assert status & ~128 == 16 | running, hex(status)
    return status


def rules(owner, pins, mode='pp'):
    return [(0, p, pin(owner, mode)) for p in pins]


def bits(value, n=8):
    return [(value >> i) & 1 for i in reversed(range(n))]


def number(seq):
    v = 0
    for b in seq:
        v = (v << 1) | b
    return v
