"""Single-shot 60 MHz firmware profiles. Emit a sealed 48-bit SPI stream as hex."""
import argparse
from itertools import groupby

from omega import image, pin


def hdlc(octets):
    """Check one fixed-length, bit-synchronous frame. Size excludes flags and FCS."""
    if not 2 <= octets <= 29:
        raise ValueError("2..29 octets before the FCS")
    flag = [op for bit in "01111110" for op in (f"if 4 {1-int(bit)} bad", "tick 60")]
    code = ["jmp begin", "bad: halt", "abort: pin 5 high @48", "pin 5 z", "halt",
            "six: tick 60", "if 4 1 abort", "jmp bad",
            "begin: seek 4 0 16", "anchor", "tick 30", *flag,
            f"count {8*(octets+2)}"]
    # Five states remember the run of ones. Stuffed zeros consume time only.
    for n in range(5):
        code += [f"s{n}: if 4 0 zero", "imm 128", "codec crc 0", "tick 60"]
        if n == 4:
            code += ["if 4 1 six", "tick 60"]
        code += [f"loop s{(n+1)%5}", "jmp closing"]
    code += ["zero: imm 0", "codec crc 0", "tick 60", "loop s0", "closing:", *flag]
    # 0xf0b8 reflected residue is 0x1d0f in the MSB-first engine.
    # Feed the upper octet back to shift it out without XOR feedback.
    for byte in (0x1d, 0x0f):
        if byte == 0x0f:
            code += ["pack"] + ["codec crc 0"] * 8
        code += ["pack"]
        for bit in f"{byte:08b}":
            code += ["out 2 msb pp", f"if 14 {1-int(bit)} bad"]
    code += ["pin 2 z", "pin 5 high @16", "pin 5 z", "halt"]
    cfg = [(0, p, pin(0, "pp")) for p in (2, 5)]
    cfg += [(0, 40, 4), (0, 41, 0x10210000), (0, 42, 0xffff0000)]
    return {0: "\n".join(code)}, cfg


def remote_terminal(address=3, data=(0xa55a, 0x1973)):
    """Respond to one RT transmit command for subaddress 2 or 3, word count 1."""
    if not 0 <= address < 31 or len(data) != 2 or not all(0 <= x <= 65535 for x in data):
        raise ValueError("Unicast RT address and two 16-bit words required")

    def halves(value, sync="111000"):
        bits = f"{value:016b}" + str(1 - value.bit_count() % 2)
        return sync + "".join("10" if bit == "1" else "01" for bit in bits)

    def match(pattern):
        for level in pattern:
            yield f"if 6 {1-int(level)} bad"
            yield "delay 29"

    cmd = [halves((address << 11) | 0x400 | sub << 5 | 1) for sub in (2, 3)]
    # Split at the final subaddress bit. Both paths check the full parity cell.
    code = ["jmp begin", "bad: halt", "begin: seek 6 1 16", "delay 12",
            *match(cmd[0][:26]), "if 6 1 sub3", *match(cmd[0][26:]), "jmp reply2",
            "sub3:", *match(cmd[1][26:]), "jmp reply3"]
    for i, word in enumerate(data):
        code += [f"reply{i+2}: delay {341-2*i}"]
        for level, cells in groupby(halves(address << 11) + halves(word, "000111")):
            clocks = 30 * len(list(cells))
            code += [f"pin 7 {'high' if level == '1' else 'low'} @{min(64, clocks)}"]
            if clocks > 64:
                code += [f"delay {clocks-64}"]
        code += ["pin 7 z", "halt"]
    return {1: "\n".join(code)}, [(0, 7, pin(1, "pp"))]


def swd():
    """Read DP IDCODE. Use P3 for retry state, parity, then a result record."""
    code = """
    pin 3 low
    pin 1 low
    request: imm 0xa5
    count 8
    tx: out 0 lsb pp @10
    call clock
    loop tx
    pin 0 z @10
    call clock
    delay 10
    if 0 1 ack1
    call clock
    if 0 1 ack2
    call clock
    if 0 0 invalid
    call turn
    pin 3 low
    pin 1 z
    pin 3 high @40
    pin 3 z
    halt
    ack2: call clock
    if 0 1 invalid
    call turn
    if 15 1 exhausted
    pin 3 high
    jmp request
    exhausted: pin 3 low
    pin 1 z
    pin 3 high @32
    pin 3 z
    halt
    ack1: call clock
    if 0 1 bad2
    call clock
    if 0 1 invalid
    call clock
    pin 3 low
    """
    for i in range(4):
        code += f"call byte\nsave {i}\n"
    code += """
    delay 10
    call parity
    call turn
    if 15 1 corrupt
    pin 3 low
    pin 1 z
    pin 3 high @16
    pin 3 low @5
    jmp publish
    corrupt: pin 3 low
    pin 1 z
    pin 3 high @24
    pin 3 z
    halt
    bad2: call clock
    invalid: call turn
    pin 3 low
    pin 1 z
    pin 3 high @48
    pin 3 z
    halt
    byte: count 8
    bit: delay 10
    in 0 lsb
    call parity
    call clock
    loop bit
    ret
    parity: if 0 0 unchanged
    if 15 1 down
    pin 3 high
    ret
    down: pin 3 low
    unchanged: ret
    turn: call clock
    call clock
    pin 0 low @10
    call clock
    ret
    clock: pin 1 high @40
    pin 1 low @40
    ret
    publish:
    """
    for i in range(4):
        code += f"load {i}\n" + "out 3 lsb pp @4\n" * 8
    code += "pin 3 z\nhalt"
    return {2: code}, [(0, p, pin(2, "pp")) for p in (0, 1, 3)]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile", choices=("hdlc", "rt", "swd"))
    parser.add_argument("--octets", type=int, default=12, help="HDLC size before FCS")
    args = parser.parse_args()
    profiles = {"hdlc": lambda: hdlc(args.octets), "rt": remote_terminal, "swd": swd}
    for frame in image(*profiles[args.profile]()):
        print(f"{frame:012x}")
