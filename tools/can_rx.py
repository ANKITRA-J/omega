"""Generate an Omega 2.0A data-frame receiver for an isolated, nominal-rate bus.

P4 RXD, P5 TXD (external recessive pull-up), P0/P1 de-stuffed bit and strobe,
P2 CRC scratch/done, P3 CRC valid, P6 abort. Outputs need separate pads.
"""
from omega import assemble, pin


def receiver(period=120, repeat=False):
    if period not in (72, 144, 288, 120, 240, 480):
        raise ValueError("Use 500, 250 or 125 kbit/s at 36 or 60 MHz")
    # E0 tracks both polarities, including a stuff bit immediately after CRC.
    # The same TICK epoch spans every branch of the run-length machine.
    rx = ["scale 10", "sof: wait 4 0 16", "anchor", f"tick {period//2}", "if 4 1 abort", "jmp b01",
          "abort: pin 6 high @8", "pin 1 high @10", "pin 1 low", "delay 25",
          "pin 6 low", "jmp done",
          "delimiter: if 4 0 done", "if 15 0 done", f"tick {period//2-4}",
          "pin 5 low", f"tick {period}", "pin 5 z", "done:"]
    # Look for ten idle samples before rearming. In a valid frame the
    # recessive ACK delimiter, EOF and intermission give eleven bits.
    if repeat:
        rx += ["sync: seek 4 1 16", "count 10", f"idle: delay {period-4}",
               "if 4 0 sync", "loop idle", "jmp sof"]
    else:
        rx += ["halt"]
    for bit in range(2):
        for n in range(1, 6):
            rx += [f"b{bit}{n}: pin 0 {('low','high')[bit]}", "pin 1 high @10",
                   "pin 1 low", f"tick {period}"]
            if n == 5:
                rx += [f"if 4 {bit} abort", f"tick {period}"]
                previous, length = 1-bit, 1
            else:
                previous, length = bit, n
            rx += ["if 14 1 delimiter", f"if 4 {previous} b{previous}{length+1}",
                   f"jmp b{1-previous}1"]

    # E1 consumes one sample per rising strobe. CRC-15/CAN is left-aligned.
    # Feeding the received CRC through the same recurrence gives residue zero.
    check = ["scale 10", "jmp header", "bad: pin 3 low", "jmp finish",
             "good: pin 3 high", "finish: pin 2 high", f"delay {4*period}"]
    check += ["pin 2 low", "pin 3 low", "codec reset 0", "jmp header"] if repeat else ["halt"]
    check += ["take: seek 13 1 16", "if 12 1 one",
             "imm 0", "jmp crc", "one: imm 128", "crc: codec crc 0",
             "seek 13 0 16", "ret",
             "header: count 12", "first: call take", "loop first",
             "count 3", "format: call take", "if 12 1 bad", "loop format",
             "jmp dlc1"]

    def length_tree(node, depth):
        label = f"dlc{node}: "
        if (node << (4-depth)) - 16 > 8:
            return [label + "jmp bad"]
        if depth == 4:
            return [label + f"count {15+8*(node-16)}", "jmp remaining"]
        return ([label + "call take", f"if 12 1 dlc{2*node+1}"] +
                length_tree(node*2, depth+1) + length_tree(node*2+1, depth+1))

    check += length_tree(1, 0)
    check += ["remaining: call take", "loop remaining"]
    # PACK exposes the high octet. If that octet is zero, eight zero steps
    # expose the remaining seven bits without polynomial feedback.
    for i in range(2):
        if i:
            check += ["imm 0"] + ["codec crc 0"]*8
        check += ["pack"] + ["out 2 msb pp", "if 14 1 bad"]*(8-i)
    check += ["jmp good"]
    # Test the abort marker after returning, keeping the call stack balanced.
    check = [op for line in check for op in
             ([line, "if 6 1 bad"] if line.endswith("call take") else [line])]
    programs = {0: "\n".join(rx), 1: "\n".join(check)}
    for source in programs.values():
        assemble(source)
    config = [(0, p, pin(int(p in (2, 3)), "pp")) for p in (0, 1, 2, 3, 5, 6)]
    config += [(0, 40, 5), (0, 41, 0x4599 << 17), (0, 42, 0)]
    return programs, config
