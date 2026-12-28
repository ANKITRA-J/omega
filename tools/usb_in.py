"""Compile a two-report low-speed interrupt IN endpoint for frozen Omega.

P0 D-, P1 D+ at the digital interface. P2 dispatch, P3 toggle, P4 ready and
P6 empty are reserved coordination pads. The endpoint starts configured.
"""
from itertools import groupby
from omega import assemble, pin


def token(address, ep):
    if not (1 <= address <= 127 and 1 <= ep <= 15):
        raise ValueError("Configured address 1..127 and endpoint 1..15 required")
    field = (ep << 7) | address
    crc = 31
    for i in range(11):
        crc = (crc >> 1) ^ (0x14 if (crc ^ (field >> i)) & 1 else 0)
    return bytes([0x69]) + (field | ((31 ^ crc) << 11)).to_bytes(2, 'little')


def packet(pid, data):
    if len(data) > 8:
        raise ValueError("Maximum eight bytes per low-speed report")
    crc = 0xffff
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ (0xa001 if crc & 1 else 0)
    return bytes([pid]) + data + (crc ^ 0xffff).to_bytes(2, 'little')


def cells(packet_bytes):
    line, ones = 1, 0
    out = []
    for byte in b'\x80' + packet_bytes:
        for i in range(8):
            if byte & (1 << i):
                ones += 1
            else:
                line ^= 3
                ones = 0
            out.append(line)
            if ones == 6:
                line ^= 3
                out.append(line)
                ones = 0
    return out + [0, 0, 1]


def match(raw, bad, period):
    # Fall-through comparisons take one clock each. Check both wires,
    # including the PID complement, token address/endpoint, CRC5 and EOP.
    rows = [f"delay {period//2-3}"]
    for level in cells(raw):
        rows += [f"if 0 {1-(level & 1)} {bad}", f"if 1 {1-(level >> 1)} {bad}", f"delay {period-2}"]
    return rows[:-1]


def transmitter(lane, packets, period):
    rows = ["scale 10", "next: seek 14 1 16", "if 6 1 empty", "if 15 1 second",
            "jmp data0", "second: jmp data1", "empty: jmp nak"]
    for tag, packet_bytes in zip(("data0", "data1", "nak"), packets):
        rows.append(tag + ":")
        for state, run in groupby((v >> lane) & 1 for v in cells(packet_bytes)):
            n = period * len(list(run))
            rows.append(f"pin {lane} {('low', 'high')[state]} @{min(64,n)}")
            if n > 64:
                rows.append(f"delay {n-64}")
        rows.extend([f"pin {lane} z", "jmp next"])
    return "\n".join(rows)


def endpoint(address, ep, first, second, period=40):
    if period not in (24, 40):
        raise ValueError("Use 24 or 40 clocks per bit for 36 or 60 MHz")
    # A fixed token is a complete wire comparator including stuffed bits.
    # Re-arm on a long idle after unrelated traffic. Interrupt polls are sparse.
    dispatch = ["scale 10", "next: seek 0 0 16", "jmp parse",
                "ignore: count 90", "idle: if 0 0 ignore", "if 1 1 ignore",
                "loop idle", "jmp next", "parse:"]
    dispatch += match(token(address, ep), "ignore", period)
    dispatch += [f"delay {period*3-12}", "pin 2 high @16", "pin 2 low",
                 "seek 4 1 16", "seek 4 0 16", "jmp next"]
    # E3 waits for the local packet's SE0. Recheck it to avoid interpreting
    # a differential transition between the two IF instructions as SE0.
    ack = ["scale 10", "listen: seek 14 1 16", f"delay {period*12}", "end: if 0 1 end", "if 1 1 end",
           "delay 7", "if 0 1 end", "if 1 1 end", "seek 0 1 16",
           "if 6 1 ready", f"count {2*period+4}", "poll: if 0 0 received", "loop poll",
           "jmp ready", "bad: delay 800", "ready: pin 4 high @12", "pin 4 low",
           "jmp listen", "received:"]
    ack += match(b'\xd2', "bad", period)
    ack += ["if 15 1 drained", "pin 3 high", "jmp ready",
            "drained: pin 6 high", "jmp ready"]
    packets = [packet(0xc3, bytes(first)), packet(0x4b, bytes(second)), b'\x5a']
    programs = {lane: transmitter(lane, packets, period) for lane in range(2)}
    programs.update({2: "\n".join(dispatch), 3: "\n".join(ack)})
    for source in programs.values():
        assemble(source)
    return programs, [(0, p, pin(owner, "pp")) for p, owner in
                      ((0, 0), (1, 1), (2, 2), (3, 3), (4, 3), (6, 3))]
