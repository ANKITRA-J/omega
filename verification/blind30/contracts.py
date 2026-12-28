"""Hand translations of the 30 public briefs, for the supplied input domain.

An expectation is a list of bursts. Each burst specifies the causal event,
a launch interval, and exact observable transitions relative to launch.
Only the task number and the external pad bytes enter this module.
"""


def bits(value, count=8):
    return [(value >> i) & 1 for i in range(count)]


def number(lsb):
    return sum(bit << i for i, bit in enumerate(lsb))


def frame(byte):
    return [0, *bits(byte), 1]


def serial(data, period, release=True):
    changes = [(i * period, 4, bit * 4) for i, bit in enumerate(data)
               if not i or data[i - 1] != bit]
    if release:
        changes.append((len(data) * period, 0, 0))
    return changes


def clocked(data, pin, setup, half):
    """P1 initially released. Drive low between pulses. Release data first."""
    mask = 1 << pin
    changes = []
    t = 0
    for i, bit in enumerate(data):
        value = bit << pin
        if not i or bit != data[i - 1]:
            changes.append((t, mask | (2 if i else 0), value))
        changes.append((t + setup, mask | 2, value | 2))
        changes.append((t + setup + half, mask | 2, value))
        t += setup + 2 * half
    return changes + [(t, 2, 0), (t + 1, 0, 0)]


def expected(task, pads):
    def level(t, pin=4):
        return (pads[t] >> pin) & 1

    def transitions(pin, to):
        return [t for t in range(1, len(pads))
                if level(t, pin) == to and level(t - 1, pin) != to]

    def sample(start, period, count):
        return [level(start + k * period + period // 2) for k in range(count)]

    falls, rises = transitions(4, 0), transitions(4, 1)
    lows = [(f, r) for f, r in zip(falls, rises) if f < r]
    widths = [r - f for f, r in lows]
    gaps = [f - r for f, r in zip(falls[1:], rises)]
    plan = []

    def burst(trigger, changes, tol=8, *, window=None, mask=255):
        # Two synchronizer cycles and a pin instruction. Never allow an
        # effect before its cause. Explicit public windows take precedence.
        lo, hi = window or (trigger, trigger + 3 + tol)
        plan.append(dict(trigger=trigger, launch=(lo, hi), mask=mask, changes=changes))

    def pulse(trigger, duration, tol=8, *, pin=2, high=False, separate=False, window=None):
        oe = 1 << pin
        burst(trigger, [(0, oe, oe if high else 0), (duration, 0, 0)],
              tol, window=window, mask=oe if separate else 255)

    if task == 1:
        if 30 <= widths[0] <= 60:
            t = rises[0]
            pulse(t, 10, window=(t + 3, t + 18))
    elif task == 2:
        if min(widths[:2]) >= 48 and gaps[0] <= 40:
            pulse(rises[1], 12)
    elif task == 3:
        count = 1 + (widths[0] >= 40) + (widths[0] >= 100)
        burst(rises[0], serial([0, 1] * (count - 1) + [0], 8))
    elif task == 4:
        if widths[0] >= 96 and gaps[0] <= 48:
            pulse(falls[1], 14)
    elif task == 5:
        deadline = falls[0] + 200
        if not level(deadline):
            pulse(deadline, 16, 12, pin=3)
    elif task in (6, 7, 30):
        # Short names in the filenames do not override the parity text.
        n, period, target, duration = {6: (7, 64, 0x2a, 10), 7: (8, 64, 0xb4, 12),
                                       30: (4, 48, 0xd, 14)}[task]
        data = sample(falls[0], period, n + 3)
        field = 1 if task == 7 else (target.bit_count() % 2) ^ int(task == 6)
        if data == [0, *bits(target, n), field, 1]:
            pulse(falls[0] + (n + 2) * period + period // 2, duration)
    elif task == 8:
        halves = sample(rises[0], 40, 10)
        if all(a != b for a, b in zip(halves[::2], halves[1::2])):
            if halves[::2] == [1, *reversed(bits(9, 4))]:
                pulse(rises[0] + 9 * 40 + 20, 16, high=True)
    elif task in (9, 19, 23, 25):
        period = widths[0] if task == 19 else (80 if task == 9 else 64)
        phase = period // 2
        starts = [falls[0]]
        if task == 19:
            assert 40 <= period <= 220
            assert sample(falls[0], period, 11) == frame(0x55) + [1]
            starts[0] += 11 * period
            phase = max(40, phase)
        if task == 25:
            starts.append(next(t for t in falls if t >= starts[0] + 10 * period))
            assert starts[1] - starts[0] >= 10 * period + 128
        for i, start in enumerate(starts):
            data = sample(start, period, 10)
            if data[0] or not data[-1]:
                assert task == 9
                continue
            byte = number(data[1:9])
            reply = byte if task == 19 else byte ^ 255
            burst(start + 9 * period + phase, serial(frame(reply), period, i == len(starts) - 1),
                  {9: 8, 19: 10, 23: 10, 25: 12}[task])
    elif task == 10:
        symbols = [sum(w >= b for b in (40, 76, 120)) for w in widths]
        if symbols == [0, 2, 1, 0]:
            pulse(rises[3], 12)
    elif task == 11:
        assert len(rises) == len(falls) == 3
        for i, (up, down) in enumerate(zip(rises, falls)):
            burst(up, [(0, 4, 4)])
            burst(down, [(0, 4, 0)] + ([(1, 0, 0)] if i == 2 else []))
    elif task == 12:
        if widths[0] >= 100:
            up, down = transitions(5, 1), transitions(5, 0)
            assert len(up) == len(down) == 8
            pulse(rises[0], 20, window=(rises[0], up[0] - 20))
            last = 1
            for a, b, bit in zip(up, down, bits(0xc3)):
                if bit != last:
                    burst(a, [(0, 4 if not bit else 0, 0)], window=(a, b - 1))
                last = bit
    elif task == 13:
        cs, end = transitions(6, 0)[0], transitions(6, 1)[0]
        data = [level(t) for t in transitions(5, 1) if cs <= t < end]
        assert len(data) == 4
        burst(end, clocked(data[::-1], 2, 8, 12), 16)
    elif task == 14:
        if level(rises[0], 5):
            pulse(rises[0], 64)
            burst(rises[0] + 64, clocked(bits(0xa5), 0, 6, 10))
    elif task == 15:
        up = transitions(5, 1)
        cmd = 2 * level(up[0]) + level(up[1])
        if cmd in (1, 2):
            burst(up[1], clocked(bits({1: 0x3c, 2: 0xc3}[cmd]), 0, 6, 10))
    elif task == 16:
        pulse(rises[0], max(16, min(200, widths[0] // 2)))
    elif task == 17:
        burst(rises[0], serial([0, 1, 0, 1], max(20, min(250, widths[0]))))
    elif task == 18:
        if 60 <= widths[0] <= 140:
            pulse(rises[0], 20)
    elif task == 20:
        assert len(falls) == 3
        for t in falls:
            pulse(t, 12)
    elif task == 21:
        burst(falls[0], serial(bits(0x5a), 40))
    elif task == 22:
        pulse(falls[0], 20, pin=0, separate=True)
        pulse(transitions(5, 0)[0], 35, pin=1, separate=True)
    elif task == 24:
        for t, token in sorted([(falls[0], 1), (transitions(5, 0)[0], 3)]):
            burst(t, serial(bits(token, 2), 16), 18)
    elif task == 26:
        a, b, c = widths
        if 40 <= a <= 60 and 20 <= gaps[0] <= 40 and 40 <= b <= 60 and c >= 100:
            pulse(rises[2], 20)
    elif task == 27:
        end = next(r for f, r in lows if r - f >= 150)
        start = next(f for f in falls if f > end)
        if sample(start, 64, 10) == frame(0xe7):
            pulse(start + 9 * 64 + 32, 16)
    elif task == 28:
        if (len(widths) == 6 and all(20 <= w <= 40 for w in widths[:3])
                and all(60 <= w <= 100 for w in widths[3:])):
            pulse(rises[5], 30)
    elif task == 29:
        # t+20 would be the return-high edge. Sample the active half at t+10.
        slots = [rises[0] + 20 + 40 * i for i in range(4)]
        if widths[0] == 20 and all(not level(t + 10) for t in slots):
            pulse(slots[-1] + 10, 16, 12)
    else:
        raise ValueError(task)
    return plan
