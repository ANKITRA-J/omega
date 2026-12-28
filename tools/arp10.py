"""Compile a one-request Ethernet/IPv4 ARP responder for 60 MHz Omega.

P4 receives ideal Manchester with idle low, P5 frames RX. P2 is
10 Mb/s NRZ, P3 is a 10 MHz phase clock, P7 is TX enable. Combine P2 XOR P3
outside the core for Manchester. P0, P1 and P6 are coordination pads.
"""
from omega import pin, assemble


def reverse(byte):
    return int(f"{byte:08b}"[::-1], 2)


def compare(data):
    # P4 carries the logical bit during the second half of each cell.
    return [op for v in data for b in range(8)
            for op in (f"if 4 {1-((v >> b) & 1)} bad", "delay 5")]


def receive(mac, ip):
    # E0 samples the second half bit one clock after its start, reversing
    # octets for the MSB-first CRC codec. Store the six SHA bytes locally.
    # Four SPA bytes wait in E2's FIFO and return to E0 before transmission.
    rows = ["scale 9", "seek 5 1 16", "delay 386"]
    octet = ["in 4 msb @6"]*7 + ["in 4 msb", "put 1 data rx"]
    # COUNT takes the last clock before bit zero. Observe the center of the
    # three-clock half. Pay LOOP and register saves within each final cell.
    rows += ["count 22", "before:", *octet, "nop", "loop before", "delay 2"]
    for i in range(6):
        rows += [*octet, f"save {i}", "delay 3"]
    rows[-1] = "delay 2"
    # Let E1 finish its residue check even when E3 rejects the frame length.
    # Otherwise the drop pulse can end before E1 starts waiting for it.
    rows += ["count 4", "spa:", *octet, "put 2 data rx", "loop spa",
             "nop", "count 32", "after:", *octet, "nop", "loop after",
             "delay 197", "if 13 0 drop",
             "if 14 0 drop", "if 15 0 drop", "jmp answer",
             "drop: pin 6 high @24", "halt"]

    def send(data):
        return [op for v in data for op in (f"imm {reverse(v)}", "put 1 data tx")]

    # Send a short prefill before releasing the two lockstep output lanes.
    rows += ["answer: delay 360", "imm 170", "put 1 data tx", "put 1 data tx", "put 1 data tx",
             "delay 30", "pin 0 high", "pin 6 high", "count 4",
             "pre: put 1 data tx", "loop pre", *send(b'\xd5'),
             "call remote", "call local", *send(bytes.fromhex('08060001080006040002')),
             "call local", *send(ip), "call remote", "count 4",
             "recipient: get", "put 1 data rx", "loop recipient",
             "imm 0", "count 18", "pad: put 1 data tx", "loop pad", "halt",
             "local:", *send(mac), "ret", "remote:"]
    for i in range(6):
        rows += [f"load {i}", "put 1 data tx"]
    return rows + ["ret"]


def fcs():
    # E1 validates RX by the full unreflected residue. PACK followed by
    # eight CRC steps on the current high byte shifts the CRC by one byte
    # with zero feedback, exposing the next byte. Reuse this for TX FCS.
    shift = ["pack"] + ["codec crc 0"]*8
    rows = ["scale 9", "seek 5 1 16", "count 64", "rx: get"] + ["codec crc 0"]*8 + ["loop rx", "jmp verify",
            "bad: pin 1 low", "jmp wait", "verify:"]
    for i, byte in enumerate(bytes.fromhex("c704dd7b")):
        rows += ["pack"]
        for bit in f"{byte:08b}":
            rows += ["out 1 msb pp", f"if 13 {1-int(bit)} bad"]
        if i != 3:
            rows += shift
    rows += ["pin 1 high", "wait: seek 6 1 16", "if 12 0 stop", "jmp tx",
             "stop: halt", "tx: codec reset 0", "count 8", "preamble: get", "put 2 data tx",
             "loop preamble", "count 60", "body: get", "put 2 data tx"]
    rows += ["codec crc 0"]*8 + ["loop body", "count 4", "crc: pack", "invert",
                                   "put 2 data tx", *shift, "loop crc", "halt"]
    return rows


def serializer(ip):
    # E2 verifies the preamble, SFD, broadcast destination and target IP.
    # Compare only the second half of each ideal Manchester input cell.
    rows = ["scale 9", "count 7", "seek 5 1 16", "delay 3", "sync:"]
    for label, byte, gap in (("sync", 0x55, 2), ("broadcast", 0xff, 1538)):
        if label == "broadcast":
            rows += ["count 6", "broadcast:"]
        # The second loop skips another 32 octets to the target address.
        rows += compare([byte])[:-1] + ["delay 2", f"loop {label}", f"delay {gap}"]
        if label == "sync":
            rows += compare([0xd5])[:-1] + ["delay 4"]
    rows += [*compare(ip), "pin 2 high", "jmp ready", "bad: pin 2 low",
             "ready: seek 6 1 16", "if 12 0 stop", "jmp start", "stop: halt",
             "start: count 4", "ip: get", "put 0 data rx", "loop ip",
             "delay 9", "count 71", "get", "pin 7 high", "out 2 msb pp @5"]
    # P2 already holds the first preamble one at TX enable. Consume it one
    # clock later and pay the next GET inside the final bit of this octet.
    rows += ["out 2 msb pp @6"]*6 + ["out 2 msb pp @5", "word: get"]
    rows += ["out 2 msb pp @6"]*7 + ["out 2 msb pp @2", "loop word", "delay 3",
                                      "pin 7 low", "pin 2 z", "halt"]
    return rows


def phase():
    # E3 filters the EtherType, hardware/protocol types, lengths and opcode.
    # CODEC STUFF with insertion disabled has one clock of emission latency.
    # Issue at offset 2 and the falling edge lands at 3 while LOOP refills.
    rows = ["scale 9", "seek 5 1 16", "delay 960", "jmp check",
            "bad: pin 3 low", "ready: seek 6 1 16", "if 12 0 stop", "jmp start",
            "stop: halt", "check:"]
    rows += compare(bytes.fromhex('08060001080006040001'))
    # Sample RX valid on both sides of the 72-byte frame boundary.
    rows += ["delay 2011", "if 5 0 bad", "if 5 1 bad",
             "pin 3 high", "jmp ready", "start: count 72", "delay 29", "clock:"]
    for i in range(8):
        rows += ["pin 3 high", "imm 0", "codec stuff 3",
                 "delay 3" if i < 7 else "loop clock"]
    return rows + ["delay 2", "pin 3 z", "halt"]


def responder(mac=bytes.fromhex('020000000001'), ip=bytes([192, 0, 2, 1])):
    if len(mac) != 6 or mac[0] & 1 or len(ip) != 4:
        raise ValueError("Use a unicast MAC and four IPv4 octets")
    programs = {n: "\n".join(lines) for n, lines in enumerate(
        [receive(mac, ip), fcs(), serializer(ip), phase()])}
    for source in programs.values():
        assemble(source)
    cfg = [(0, p, pin(lane, "pp")) for p, lane in
           ((0, 0), (1, 1), (2, 2), (3, 3), (6, 0), (7, 2))]
    return programs, cfg + [(0, 40, 5), (1, 40, 7)]
