"""Independent wire peers for the three interactive link images on frozen RTL."""
from random import Random
from zlib import crc32

from pins import assemble, boot, finish, sample
import arp10
import can_rx
import usb_in


def start(bundle, idle):
    code, cfg = bundle
    sizes = [len(assemble(s)) for s in code.values()]
    assert max(sizes) <= 256
    boot(code, cfg, idle)
    return sizes


def capture(external, allowed):
    samples = sample(external)
    mask = 0xfe0000 | ((255 ^ allowed) << 8)
    for i, value in enumerate(samples):
        assert not value & mask, (i, hex(value))
    return samples


def can_frame(identifier, payload, fmt="000", dlc=None, flip=0):
    # Polynomial long division, independent of the device's bitwise codec.
    length = len(payload) if dlc is None else dlc
    field = (f"0{identifier:011b}{fmt}{length:04b}" +
             "".join(f"{b:08b}" for b in payload))
    rem = int(field, 2) << 15
    while rem.bit_length() > 15:
        rem ^= 0xc599 << (rem.bit_length() - 16)
    raw = field + f"{rem ^ flip:015b}"
    wire = ""
    inserts = []
    for b in raw:
        wire += b
        if wire.endswith(b * 5):
            inserts.append(len(wire))
            wire += "0" if b == "1" else "1"
    return raw, wire, inserts


def can_case(period, frame, good, offset, delimiter="1", jitter=None):
    raw, wire, _ = frame
    clocks = [0] + [jitter.randint(-3, 3) if jitter else 0 for _ in wire] + [0]
    pads = bytearray([48] * offset)
    for i, b in enumerate(wire + delimiter):
        pads.extend(bytes([48 if b == "1" else 32]) * (period + clocks[i+1] - clocks[i]))
    slot = len(pads)
    pads.extend(b"\x30" * (12 * period))  # ACK, delimiter, EOF and intermission
    samples = capture(pads, 0x6f)
    driven = [i for i, v in enumerate(samples) if v & 0x2000]
    assert driven == (list(range(slot, slot+period)) if good else []), (
        period, raw, slot, driven[:1], len(driven))
    assert all(samples[i] & 32 == 0 for i in driven)
    if good:
        strobes = [v for i, v in enumerate(samples) if v & 2 and not samples[i-1] & 2]
        assert all(v & 0x300 == 0x300 for v in strobes)
        assert "".join(str(v & 1) for v in strobes) == raw
    return samples[-1]


def test_can(mhz):
    rng = Random(4599)
    for period in (2*mhz, 4*mhz, 8*mhz):
        good = bad = 0
        sizes = start(can_rx.receiver(period, repeat=True), 48)
        for n in range(9):
            for ident, data in [(0, bytes(n)), (2047, b"\xff"*n),
                                (rng.randrange(2048), rng.randbytes(n))]:
                can_case(period, can_frame(ident, data), True, 100 if good == 0 else 0)
                good += 1
            can_case(period, can_frame(0x55a, rng.randbytes(n)), True, 0, jitter=rng)
            good += 1
        for bit in range(15):
            can_case(period, can_frame(66, b"hello", flip=1 << bit), False, 0)
            bad += 1
        # Exercise both stuffing polarities and an insertion after the CRC.
        tail = next(f for f in (can_frame(i, b"") for i in range(2048))
                    if f[2] and f[2][-1] == len(f[1])-1)
        can_case(period, tail, True, 0)
        good += 1
        for raw, wire, inserted in (can_frame(0, b""), can_frame(2047, b""), tail):
            i = inserted[-1] if raw == tail[0] else inserted[0]
            corrupt = wire[:i] + wire[i-1] + wire[i+1:]
            can_case(period, (raw, corrupt, []), False, 0)
            bad += 1
        can_case(period, can_frame(0x123, b"\xab"), False, 0, delimiter="0")
        bad += 1
        for fmt in ("100", "010", "001"):
            can_case(period, can_frame(0x600, b"", fmt=fmt), False, 0)
            bad += 1
        for dlc in range(9, 16):
            can_case(period, can_frame(0x601, b"", dlc=dlc), False, 0)
            bad += 1
        can_case(period, can_frame(0x457, b"recovery"), True, 0)
        good += 1
        if period == 2*mhz:
            # Keep one image running through another 400 frames at 500 kbit/s.
            # Every third CRC has one corrupted bit, with stuffing recomputed.
            for i in range(400):
                flip = 0 if i % 3 else 1 << rng.randrange(15)
                frame = can_frame(rng.randrange(2048), rng.randbytes(rng.randrange(9)), flip=flip)
                can_case(period, frame, not flip, 0, jitter=rng)
                good += not flip
                bad += bool(flip)
        finish(3)
        start(can_rx.receiver(period), 48)
        assert not can_case(period, can_frame(0x123, bytes(range(8))), True, 51) & 0xff00
        finish()
        print(f"CAN {mhz} MHz {1000*mhz//period} kbit/s words={sizes} continuous ACK={good} "
              f"silent={bad} single=1 ACK width={period} clocks")


def lsb(data):
    return "".join(f"{b:08b}"[::-1] for b in data)


def usb_crc(bits, width, poly):
    # MSB-first form with wire-order input, unlike the compiler's LSB shifts.
    mask = (1 << width) - 1
    crc = mask
    for b in bits:
        top = (crc >> (width-1)) ^ int(b)
        crc = ((crc << 1) & mask) ^ (poly if top else 0)
    return crc


def in_token(address, ep, error=0):
    field = f"{ep:04b}{address:07b}"
    crc = usb_crc(field[::-1], 5, 5) ^ 31
    bits = field[::-1] + f"{crc:05b}"
    return b"\x69" + (int(bits[::-1], 2) ^ error).to_bytes(2, "little")


def usb_wire(packet, period):
    line = 1
    cells = []
    for b in lsb(b"\x80" + packet).replace("111111", "1111110"):
        if b == "0":
            line = 3 - line
        cells.append(line)
    return b"".join(bytes([s])*period for s in cells + [0, 0, 1])


def usb_decode(wave, period):
    assert len(wave) % period == 0
    cells = wave[::period]
    assert all(wave[i] == cells[i//period] for i in range(len(wave)))
    assert cells[:8] == [2, 1, 2, 1, 2, 1, 2, 2] and cells[-3:] == [0, 0, 1]
    prev, ones, raw = 2, 1, ""
    for line in cells[8:-3]:
        assert line in (1, 2)
        b = int(line == prev)
        if ones == 6:
            assert b == 0
        else:
            raw += str(b)
        ones = ones+1 if b else 0
        prev = line
    assert ones != 6 and len(raw) % 8 == 0
    packet = bytes(int(raw[i:i+8][::-1], 2) for i in range(0, len(raw), 8))
    pid = packet[0]
    assert (pid >> 4) ^ (pid & 15) == 15
    if pid == 0x5a:
        assert len(packet) == 1
        return pid, None
    assert len(packet) >= 3 and usb_crc(raw[8:], 16, 0x8005) == 0x800d
    return pid, packet[1:-2]


def usb_quiet(stimulus):
    assert all(not v & 0x300 for v in capture(stimulus, 0x5f))


def usb_poll(token, expected, ack, period):
    usb_quiet(b"\x01"*700 + usb_wire(token, period))
    # Host waits for a real release rather than assuming a packet duration.
    obs = []
    while not obs or not obs[-1] & 0x300:
        obs.extend(capture(b"\x01"*10, 0x5f))
        assert len(obs) <= 230, "missing IN response"
    while obs[-1] & 0x300:
        obs.extend(capture(b"\x01"*10, 0x5f))
        assert len(obs) < 5000, "device failed to release"
    active = [i for i, v in enumerate(obs) if v & 0x300]
    assert active == list(range(active[0], active[-1]+1))
    assert all(obs[i] & 0x300 == 0x300 for i in active)
    turnaround = active[0] + period  # relative to SE0 -> J at end of IN
    assert period*2 <= turnaround <= 6.5*period
    assert usb_decode([obs[i] & 3 for i in active], period) == expected
    usb_quiet(b"\x01"*(2*period) + (usb_wire(ack, period) if ack else b"") + b"\x01"*1000)
    return turnaround


def test_usb(mhz):
    period = mhz*2//3
    rng = Random(1500)
    bundles = [(5, 1, bytes(range(8)), b"\xff"*8), (127, 15, b"", bytes(8)),
               (1, 1, b"\xff"*8, b""), (63, 7, bytes(8), bytes(8))]
    bundles += [(rng.randrange(1, 128), rng.randrange(1, 16), rng.randbytes(n),
                 rng.randbytes(8-n)) for n in range(9)]
    turns = set()
    rejected = 0
    max_words = [0]*4
    for addr, ep, a, b in bundles:
        sizes = start(usb_in.endpoint(addr, ep, a, b, period), 1)
        max_words = list(map(max, max_words, sizes))
        token = in_token(addr, ep)
        request = usb_wire(token, period)

        def wire(packet):
            return usb_wire(packet, period)

        wrong = [wire(in_token(addr, ep, 1 << bit)) for bit in range(11, 16)]
        wrong += [wire(in_token(addr ^ 1, ep)), wire(in_token(addr, ep ^ 1)),
                  wire(b"\xe1" + token[1:]), wire(b"\x79" + token[1:]),
                  request[:period] + b"\x03"*period + request[2*period:],
                  request[:-2*period]+b"\x01"*(2*period)]
        for damaged in wrong:
            usb_quiet(b"\x01"*900 + damaged + b"\x01"*1200)
            rejected += 1
        for pid, data, handshake in [(0xc3, a, None), (0xc3, a, b"\xc2"), (0xc3, a, b"\xd2"),
                                     (0x4b, b, None), (0x4b, b, b"\xd2"),
                                     (0x5a, None, None), (0x5a, None, None)]:
            if (addr, ep) == (5, 1) and pid == 0x4b and not handshake:
                usb_quiet(b"\x01"*(10000*mhz))  # 10 ms
            turns.add(usb_poll(token, (pid, data), handshake, period))
        finish(15)
    print(f"USB LS {mhz} MHz images={len(bundles)} max_words={max_words} DATA0={3*len(bundles)} "
          f"DATA1={2*len(bundles)} NAK={2*len(bundles)} silent={rejected} "
          f"SE0-to-J to K={sorted(turns)} clocks")


PREAMBLE = b"\x55"*7 + b"\xd5"
ARP = bytes.fromhex("080600010800060400")


def with_fcs(data):
    assert len(data) == 60
    return PREAMBLE + data + crc32(data).to_bytes(4, "little")


def flipped(data, bit):
    tmp = bytearray(data)
    tmp[bit//8] ^= 1 << (bit % 8)
    return bytes(tmp)


def eth_case(bundle, request, expected, lead=100, stretch=0):
    start(bundle, 0)
    wire = b"".join(b"\x20"*3 + b"\x30"*3 if b == "1" else b"\x30"*3 + b"\x20"*3
                    for b in lsb(request))
    if stretch:
        wire = wire[:len(wire)+stretch] + b"\x20"*max(0, stretch)
    samples = capture(bytes(lead) + wire + bytes(5000), 0xcf)
    active = [i for i, v in enumerate(samples) if v & 128]
    assert not samples[-1] & 0xff00, (stretch, hex(samples[-1]))
    finish()
    if expected is None:
        assert not active, (request.hex(), stretch)
        return
    gap = active[0] - lead - len(wire)
    assert gap >= 96 * 6 and active == list(range(active[0], active[0]+3456))
    bits = ""
    for i in active[::6]:
        group = samples[i:i+6]
        assert all(v & 0x8c00 == 0x8c00 for v in group)
        assert [(v >> 3) & 1 for v in group] == [1, 1, 1, 0, 0, 0]
        manchester = "".join(str(((v >> 2) ^ (v >> 3)) & 1) for v in group)
        bits += {"111000": "0", "000111": "1"}[manchester]
    reply = bytes(int(bits[i:i+8][::-1], 2) for i in range(0, len(bits), 8))
    assert reply[:8] == PREAMBLE and reply[8:-4] == expected
    assert int.from_bytes(reply[-4:], "little") == crc32(reply[8:-4])
    return gap, reply


def test_arp():
    rng = Random(826)
    good = bad = 0
    gaps = set()
    for local, ip in [(bytes.fromhex("020000000001"), bytes([192, 0, 2, 1])),
                      (bytes.fromhex("0a57c431fff0"), bytes([198, 51, 100, 253]))]:
        bundle = arp10.responder(local, ip)
        for _ in range(12):
            sha = b"\x02" + rng.randbytes(5)
            spa = bytes([ip[0], ip[1], ip[2], rng.randrange(2, 252)])
            body = b"\xff"*6 + sha + ARP + b"\x01" + sha + spa + bytes(6) + ip + rng.randbytes(18)
            expected = sha + local + ARP + b"\x02" + local + ip + sha + spa + bytes(18)
            gap, reply = eth_case(bundle, with_fcs(body), expected, rng.randrange(60, 400))
            gaps.add(gap)
            if good in (0, 1):
                print(f"ARP request {with_fcs(body).hex()}")
                print(f"ARP reply   {reply.hex()}")
            good += 1
        # Wrong destination, EtherType, types, lengths, opcode and target.
        # Each carries a new valid FCS. A CRC-only filter would reply.
        for index in (0, 5, *range(12, 22), *range(38, 42)):
            eth_case(bundle, with_fcs(flipped(body, 8*index)), None)
            bad += 1
    full = with_fcs(body)
    for bit in [0, 55, 56, 63, *range(68*8, 72*8)]:
        eth_case(bundle, flipped(full, bit), None)
        bad += 1
    for width in (-48, -1, 1, 48):
        eth_case(bundle, full, None, stretch=width)
        bad += 1
    sizes = [len(assemble(s)) for s in bundle[0].values()]
    print(f"Ethernet ARP 10 Mb/s words={sizes} replies={good} silent={bad} "
          f"RX-to-TX gap={sorted(gaps)} clocks TX=3456 clocks")


if __name__ == "__main__":
    for clock in (60, 36):
        test_can(clock)
        test_usb(clock)
    test_arp()
    print("PASS CAN RX/ACK, USB LS interrupt IN and Ethernet ARP on digital RTL")
