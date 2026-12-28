"""Independent pin peers for three single-engine profiles at 60 MHz."""
from random import Random

from pins import assemble, boot, finish, sample
from extra_links import hdlc, remote_terminal, swd


def clean(trace, allowed):
    assert all(not v & (0xfe0000 | ((~allowed & 255) << 8)) for v in trace)
    assert not trace[-1] & 0xffff
    finish()


def fcs(data):
    # Reflected bit order, independent of the firmware's MSB-first residue test.
    reg = 0xffff
    for byte in data:
        reg ^= byte
        for _ in range(8):
            reg = (reg >> 1) ^ (0x8408 if reg & 1 else 0)
    return reg ^ 0xffff


def frame_bits(data, flip=0):
    packet = data + (fcs(data) ^ flip).to_bytes(2, 'little')
    body = ''.join(f'{v:08b}'[::-1] for v in packet)
    return '01111110' + body.replace('11111', '111110') + '01111110'


def nrz(bits, start=100):
    return b'\x10' * start + b''.join(bytes([int(b) << 4]) * 60 for b in bits)


def check_event(trace, width):
    on = [t for t, v in enumerate(trace) if v & 0x2000]
    assert len(on) == width, (len(on), width)
    if width:
        assert on[-1] - on[0] == width-1 and all(trace[t] & 32 for t in on)


def test_hdlc():
    def run(data, bits, width):
        boot(*hdlc(len(data)), idle=16)
        trace = sample(nrz(bits) + b'\x10' * 600)
        clean(trace, 0x24)
        check_event(trace, width)

    assert fcs(b'123456789') == 0x906e
    rng = Random(0x7e)
    for n in range(2, 30):
        for data in (rng.randbytes(n), b'\xff' * n, bytes(n)):
            run(data, frame_bits(data), 16)
    data = b'\xff\x03\x7e\x00'
    for bit in range(16):
        run(data, frame_bits(data, 1 << bit), 0)
    bits = frame_bits(data)
    run(data, bits[:3] + '0' + bits[4:], 0)
    run(data, bits[:-1] + '1', 0)
    run(data, bits[:13] + '10' + bits[15:], 0)
    run(data, bits[:8] + '1111111' + bits[15:], 48)
    print('HDLC PASS 84 valid, 16 FCS flips, 2 bad flags, 1 stuffing error, 1 abort')


def command(sub, address=3, tx=1, count=1):
    msg = (address << 11) + (tx << 10) + (sub << 5) + count
    levels = [1]*3 + [0]*3
    for bit in [msg >> k & 1 for k in reversed(range(16))] + [1 ^ (msg.bit_count() & 1)]:
        levels.extend([bit, 1-bit])
    return levels


def manchester(levels, start=100):
    return bytes(start) + b''.join(bytes([b << 6]) * 30 for b in levels)


def decode_reply(trace, end, expected):
    active = [t for t, v in enumerate(trace) if v & 0x8000]
    if expected is None:
        assert not active
        return
    start = active[0]
    assert active == list(range(start, start + 2400))
    gap = start - end
    assert gap == 360, gap
    for i, value in enumerate(expected):
        offset = start + 1200*i
        levels = []
        for j in range(offset, offset + 1200, 30):
            cell = {v >> 7 & 1 for v in trace[j:j+30]}
            assert len(cell) == 1
            levels.append(cell.pop())
        assert levels[:6] == [1-i]*3 + [i]*3
        assert all(a != b for a, b in zip(levels[6::2], levels[7::2]))
        bits = levels[6::2]
        assert sum(bits) % 2 == 1
        word = sum(b << (15-k) for k, b in enumerate(bits[:-1]))
        assert word == value, hex(word)


def test_rt():
    def run(levels, expected=None, start=100):
        boot(*remote_terminal())
        wave = manchester(levels, start)
        trace = sample(wave + bytes(3100))
        clean(trace, 128)
        decode_reply(trace, len(wave), expected)

    for sub, data in ((2, 0xa55a), (3, 0x1973)):
        for offset in (60, 91, 159, 217):
            run(command(sub), (0x1800, data), offset)
        for i in range(40):
            levels = command(sub)
            levels[i] ^= 1
            run(levels)
    for args in ((4,), (2, 4), (2, 3, 0), (2, 3, 1, 2), (2, 31)):
        run(command(*args))
    print('1553 RT PASS 8 replies, 360-cycle gap, 80 half-cell flips, 5 other commands')


def swd_peer(value, acks, corrupt=False, other=b'', tail=300):
    """A target changes SWDIO on falling SWCLK. Check ownership on both edges."""
    cycles = []
    for ack in acks:
        response = [ack >> i & 1 for i in range(3)]
        if ack == 1:
            response += [value >> i & 1 for i in range(32)]
            response += [(value.bit_count() & 1) ^ corrupt]
        # (host drives, level). The two turnaround cycles float high.
        cycles += [(True, int(b)) for b in '10100101'] + [(False, 1)]
        cycles += [(False, b) for b in response] + [(False, 1), (True, 0)]
    trace = []
    n = previous = 0
    for t in range(8500):
        driven, bit = cycles[n] if n < len(cycles) else (False, 1)
        other_pins = other[t] if t < len(other) else 0
        v = sample([other_pins | (1 if driven else bit)])[0]
        trace.append(v)
        if (previous | v) & 2:
            assert n < len(cycles) and v & 0x200
            assert bool(v & 256) == driven, (n, hex(v))
            if driven:
                assert (v & 1) == bit, (n, hex(v))
            if not v & 2:
                n += 1
        if previous & 0x200 and not v & 0x200:
            assert n == len(cycles), (n, len(cycles))
            break
        previous = v
    else:
        raise AssertionError('SWCLK did not release')
    rest = other[len(trace):] + bytes(tail)
    trace.extend(sample(bytes(b | 1 for b in rest)))
    # P3 is scratch while SWCLK is enabled. Read its record after release.
    expected = {1: 24 if corrupt else 16, 2: 32, 4: 40}.get(acks[-1], 48)
    record = [1]*expected
    if expected == 16:
        record += [0]*8
        for byte in value.to_bytes(4, 'little'):
            record += [record[-1]]  # LOAD takes one cycle
            for i in range(8):
                record += [byte >> i & 1]*4
    assert not trace[t] & 8
    actual = [v >> 3 & 1 for v in trace[t+1:] if v & 0x800]
    assert actual == record, (acks, t, len(actual), len(record), actual[:40])
    assert all(v & 0x800 for v in trace[t+1:t+1+len(record)])
    return trace, t


def test_swd():
    rng = Random(0x5ad)
    for value in [0, 0xffffffff, 0x2ba01477, 0x80000001] + [rng.getrandbits(32) for _ in range(12)]:
        for acks in ((1,), (2, 1)):
            for corrupt in (False, True):
                boot(*swd(), idle=1)
                clean(swd_peer(value, acks, corrupt)[0], 11)
    for acks in ((2, 2), (4,), (2, 4), (0,), (3,), (5,), (6,), (7,)):
        boot(*swd(), idle=1)
        clean(swd_peer(0, acks)[0], 11)
    print('SWD PASS 32 readbacks (16 retried), 32 parity errors, 1 WAIT limit, 2 FAULT, 5 invalid ACK')


if __name__ == '__main__':
    for profile in (hdlc(12), remote_terminal(), swd()):
        for lane, asm in profile[0].items():
            print(f'E{lane} {len(assemble(asm))}/256 words')
    test_hdlc()
    test_rt()
    test_swd()
