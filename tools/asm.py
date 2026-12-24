"""Interval assembler. Standard library only, Python 3.9+."""
import argparse
from pathlib import Path
import re

OPS = "halt pin out in imm count loop jmp if wait load save delay bus late".split()
ARGS = [0, 2, 3, 2, 1, 1, 1, 1, 3, 3, 1, 1, 0, 1, 2]


def number(s, high, low=0):
    n = int(s, 0)
    if not low <= n <= high:
        raise ValueError(f"{s} outside {low}..{high}")
    return n


def encode(tokens, labels, size):
    op, *args = tokens
    code = OPS.index(op)
    span = 0
    if args and args[-1].startswith('@'):
        if op in ('if', 'wait', 'late', 'halt'):
            raise ValueError(f"{op} has no duration suffix")
        span = number(args.pop()[1:], 4096, 1) - 1
    if len(args) != ARGS[code]:
        raise ValueError(f"{op} expects {ARGS[code]} operands")

    def target(s):
        return number(str(labels.get(s, s)), size - 1)

    arg = 0
    if op in ('pin', 'out', 'in', 'if', 'wait'):
        pin = number(args[0], 7)
        if op == 'pin':
            arg = pin | (['0', '1', 'z'].index(args[1]) << 3)
        elif op in ('out', 'in'):
            arg = pin | (['lsb', 'msb'].index(args[1]) << 3)
            if op == 'out':
                arg |= ['pp', 'od'].index(args[2]) << 4
        elif op == 'if':
            arg = (number(args[1], 1) << 9) | (pin << 6) | target(args[2])
        else:
            arg = pin | (number(args[1], 1) << 3)
            span = number(args[2], 4096, 1) - 1
    elif op in ('loop', 'jmp', 'late'):
        arg = target(args[-1])
        if op == 'late':
            span = number(args[0], 4095)
    elif op in ('imm', 'bus', 'count'):
        arg = number(args[0], 255, int(op == 'count'))
    elif op in ('load', 'save'):
        arg = number(args[0], 15)
    return (code << 20) | (span << 8) | arg


def assemble(source):
    labels, lines = {}, []
    for line, raw in enumerate(source.splitlines(), 1):
        text = raw.partition('#')[0].strip().lower()
        if ':' in text:
            label, text = map(str.strip, text.split(':', 1))
            if not re.fullmatch('[a-z_][a-z_0-9]*', label) or label in labels:
                raise ValueError(f"line {line}: invalid or duplicate label {label}")
            labels[label] = len(lines)
        if text:
            lines.append((line, text.split()))
    if not 1 <= len(lines) <= 64:
        raise ValueError('expected 1..64 instructions')
    words = []
    for line, tokens in lines:
        try:
            words.append(encode(tokens, labels, len(lines)))
        except ValueError as exc:
            raise ValueError(f"line {line}: {exc}") from exc
    return words


def commands(words, registers=()):
    """Yield bytes for ui_in. Wait for uo[7] == ui[7] after EACH byte."""
    req = 0
    sequence = [0]
    for word in words:
        if not 0 <= word < 2**24:
            raise ValueError('invalid word')
        sequence.extend(0x10 | ((word >> s) & 15) for s in range(20, -1, -4))
    for index, value in enumerate(registers):
        if index > 15 or not 0 <= value <= 255:
            raise ValueError('invalid data register or byte')
        sequence.extend([0x20 | index, 0x30 | (value & 15), 0x40 | (value >> 4)])
    sequence.append(0x50)
    for cmd in sequence:
        req ^= 0x80
        yield req | cmd


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('program', type=Path)
    parser.add_argument('--host', action='store_true', help='emit ui_in after reset')
    parser.add_argument('--data', nargs='*', type=lambda s: int(s, 0), default=[])
    opts = parser.parse_args()
    try:
        image = assemble(opts.program.read_text())
        if opts.host:
            for value in commands(image, opts.data):
                print(f'{value:02x}')
        else:
            for word in image:
                print(f'{word:06x}')
    except ValueError as error:
        parser.error(str(error))
