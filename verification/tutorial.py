"""Check a pulse message at the public pins, then inspect trace SRAM through SPI."""
import argparse
from pathlib import Path
import sys

if not __debug__:
    raise RuntimeError("Enable assertions")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "verification/bench"))
from pins import boot, pin, read, sample


def decode(words, veto):
    # The receiver uses the wire contract alone. P0 has an external pull-up.
    assert len(words) == 160
    assert not any(w & 0xff or w & 0xfe00 or w >> 18 for w in words), "unexpected drive"
    low = [i for i, w in enumerate(words) if w & 0x100]
    assert low and 20 <= low[0] <= 28 and low[-1] < len(words)-1, "request or release"
    starts = [t for t in low if not words[t-1] & 0x100]
    ends = [t+1 for t in low if not words[t+1] & 0x100]
    widths = [b-a for a,b in zip(starts, ends)]
    gaps = [a-b for a,b in zip(starts[1:], ends)]
    assert widths[0] == 12 and gaps == ([6, 4] if veto else [6, 4, 4, 4, 4]), (widths, gaps)
    data = widths[1:] if veto else widths[1:-1]
    assert veto or widths[-1] == 3, "end pulse"
    assert all(w in (3, 7) for w in data), "invalid symbol"
    bits = "".join("1" if w == 7 else "0" for w in data)
    assert bits == ("10" if veto else "1010"), bits
    irq = [i for i,w in enumerate(words) if w & (1 << 17)]
    assert irq == (list(range(ends[-1], len(words))) if veto else []), "IRQ timing"
    return bits, starts, ends


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--veto", action="store_true", help="request active high at PC 7")
    parser.add_argument("--trace", action="store_true", help="print the trace SRAM words")
    args = parser.parse_args()
    program = (ROOT / "firmware/tutorial.asm").read_text().splitlines()
    if args.veto:
        assert program[7] == "pin 0 z @4"
        program[7] = "pin 0 high @4"
    boot({0: "\n".join(program)}, [(0, 0, pin(0, "od"))], idle=1)
    # Raise P4 after 20 clocks, keep it high. A released P0 reads as one.
    samples = sample(bytes([1]*20 + [17]*140))
    bits, starts, ends = decode(samples, args.veto)
    status = read()
    assert status == (0x20050 if args.veto else 0x10), hex(status)
    count = read(5) & 511
    trace = [read(i, cmd="trace") for i in range(count)]
    assert count == (7 if args.veto else 14) and 0xffffffff not in trace
    assert all(w & 0xff in (16,17) for w in trace)
    if args.trace:
        print("slot word     cause E PC delta P4 P0")
        for i,w in enumerate(trace):
            print(f"{i:4} {w:08x} {w>>28:5} {w>>26&3} {w>>18&255:2} "
                  f"{1+(w>>8&1023):5} {w>>4&1} {w&1}")
    if args.veto:
        assert trace[-1] >> 18 == ((2 << 10) | 7) and trace[-1] & 255 == 16
    else:
        assert not any(w >> 28 for w in trace)
        assert trace[-1] >> 18 == 14 and trace[-1] & 1
    # Compare edge intervals visible in SRAM with the pin capture. A frozen
    # veto entry samples the old low level before the final release.
    transitions = []
    previous, elapsed = 1, 0
    for word in trace:
        elapsed += 1 + (word >> 8 & 1023)
        if (word & 1) != previous:
            transitions.append(elapsed)
            previous ^= 1
    # Guarded lows enter the recorder directly. After OE drops the pull-up
    # returns through two synchronizer stages in this digital loopback.
    edges = sorted(starts + [t+2 for t in ends])
    if args.veto:
        edges.pop()
    assert [x-transitions[0] for x in transitions] == [t-edges[0] for t in edges]
    # A one-clock error in the first payload pulse must be caught.
    damaged = list(samples)
    damaged[ends[1]-1] ^= 0x100
    try:
        decode(damaged, args.veto)
    except AssertionError:
        pass
    else:
        raise AssertionError("corrupted pulse accepted")
    print(f"PASS bits={bits} status=0x{status:08x} entries={count} "
          f"last=0x{trace[-1]:08x} released=1 bad_width_rejected=1")


if __name__ == "__main__":
    main()
