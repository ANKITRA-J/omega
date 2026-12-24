"""All checks use the Tiny Tapeout external pins, including image loading."""
from pathlib import Path
import sys
import cocotb
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge, Timer

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from asm import assemble, commands


def program(name):
    return assemble((ROOT / 'programs' / (name + '.asm')).read_text())


class Board:
    def __init__(self, dut):
        self.d = dut

    @property
    def status(self):
        return int(self.d.uo_out.value)

    @property
    def drive(self):
        return int(self.d.uio_out.value)

    @property
    def oe(self):
        return int(self.d.uio_oe.value)

    async def tick(self, n=1):
        for _ in range(n):
            await FallingEdge(self.d.clk)

    async def reset(self):
        self.d.rst_n.value = 0
        self.d.ena.value = 1
        self.d.ui_in.value = 0
        self.d.uio_in.value = 0xff
        await self.tick(5)
        assert (self.status, self.oe, self.drive) == (0, 0, 0)
        self.d.rst_n.value = 1
        await self.tick(3)

    async def cmd(self, cmd, value=0):
        req = (self.status & 128) ^ 128
        self.d.ui_in.value = req | cmd << 4 | value
        for _ in range(10):
            await self.tick()
            if self.status & 128 == req:
                return self.status & 15
        raise AssertionError('host handshake timed out')

    async def read(self, sel, n=2):
        value = 0
        for offset in range(n):
            value |= (await self.cmd(6, sel + offset)) << (4 * offset)
        return value

    async def load(self, words, data=()):
        for b in list(commands(words, data))[:-1]:
            await self.cmd((b >> 4) & 7, b & 15)
        assert not self.status & 0x70
        assert await self.read(12) == len(words)

    async def start(self):
        await self.cmd(5)
        assert self.status & 0x60 == 0x40

    async def done(self, limit=1000, fault=0):
        for _ in range(limit):
            if not self.status & 64:
                assert bool(self.status & 32) == bool(fault)
                assert await self.read(4, 1) == fault
                return
            await self.tick()
        raise AssertionError('program did not terminate')


async def setup(dut):
    b = Board(dut)
    cocotb.start_soon(Clock(dut.clk, 20, unit='ns').start(start_high=False))
    await b.reset()
    return b


async def check_tx(b, byte, period, trace=None):
    for bit, level in enumerate([0] + [(byte >> i) & 1 for i in range(8)] + [1]):
        for cycle in range(period):
            assert (b.oe, b.drive & 1) == (1, level), f"TX bit {bit}, cycle {cycle}"
            if trace is not None:
                trace.append((b.drive & 1,))
            await b.tick()


@cocotb.test()
async def uart(dut):
    b = await setup(dut)
    await b.load(program('uart'))
    for byte in (0x55, 0, 255, 0xa6):
        await b.cmd(3, byte & 15)
        await b.cmd(4, byte >> 4)
        await b.start()
        await b.tick()
        for _ in range(436):
            assert b.oe == 1 and b.drive == 1
            await b.tick()
        await check_tx(b, byte, 434)
        assert not b.status & 0x60 and b.drive == 1


@cocotb.test()
async def spi(dut):
    """A target independently reacts to select and shifts on non-sample edges."""
    import random
    rng = random.Random(12309)
    b = await setup(dut)
    for mode in range(4):
        idle, phase = divmod(mode, 2)
        for tx, reply in [(0x93, 0xb6), (rng.randrange(256), rng.randrange(256))]:
            await b.load(program(f'spi{mode}'), [tx])
            await b.start()
            last, selected, edges, bits, trace = idle, False, [], [], []
            miso = 0
            for t in range(350):
                await b.tick()
                cs, sck, mosi = (b.drive >> 3) & 1, (b.drive >> 1) & 1, b.drive & 1
                assert not b.oe & 4
                if not cs:
                    assert b.oe & 10 == 10
                    if not selected:
                        assert sck == idle
                        selected = True
                        if phase == 0:
                            miso = reply >> 7
                    if sck != last:
                        edges.append(t)
                        if (sck != idle) != bool(phase):
                            assert b.oe & 1
                            assert mosi == (tx >> (7-len(bits))) & 1
                            bits.append(mosi)
                        elif len(bits) < 8:
                            miso = reply >> (7-len(bits)) & 1
                        last = sck
                elif selected:
                    assert sck == idle
                    trace.append((cs, sck, mosi, miso))
                    break
                dut.uio_in.value = miso << 2
                trace.append((cs, sck, mosi, miso))
            assert len(edges) == 16 and len(bits) == 8
            assert all(y-x == 16 for x, y in zip(edges, edges[1:]))
            await b.done()
            await b.cmd(2, 1)
            assert await b.read(0) == reply
            if mode == 0 and tx == 0x93:
                export('spi', 'CS_n SCK MOSI MISO', trace)


def export(name, labels, rows):
    """Save actual port samples once per 20 ns. No simulator internals."""
    path = ROOT / 'test' / 'output'
    path.mkdir(exist_ok=True)
    (path / (name + '.csv')).write_text(labels.replace(' ', ',') + '\n' +
        ''.join(','.join(map(str, row)) + '\n' for row in rows))


async def i2c_transfer(b, rate, read, nack=-1, stretch=0):
    """Resolve two open-drain drivers. Clock and data are observed on the bus."""
    addr = 0x52 << 1 | int(read)
    payload = 0x6d if read else 0x9b
    await b.load(program(f'i2c_{rate}_{"read" if read else "write"}'), [addr, 0x9b])
    b.d.uio_in.value = 255
    await b.start()
    prev_scl = prev_sda = 1
    low = high = None
    started = stopped = False
    rises, bits, trace = [], [], []
    remaining = 0
    sda_slave = 1
    for t in range(12000):
        await b.tick()
        assert b.drive & b.oe == 0, 'open-drain pin driven actively high'
        assert not b.oe & ~3
        scl, sda = int(not (b.oe & 2)), int(not (b.oe & 1))
        if remaining and scl:
            scl = 0
            remaining -= 1
        if prev_scl and not scl:
            assert started and not stopped
            if high is not None:
                assert t-high >= {100: 200, 400: 30}[rate]
            low = t
            bit = len(bits)
            sda_slave = 1
            if bit == 3:
                remaining = stretch
            if bit == 8 or (bit == 17 and not read):
                sda_slave = int(nack == bit)
            if read and 9 <= bit <= 16:
                sda_slave = (payload >> (16-bit)) & 1
        if not prev_scl and scl:
            assert t-low >= {100: 235, 400: 65}[rate]
            high = t
            rises.append(t)
            if len(bits) == 8 or len(bits) == 17 or (read and 9 <= len(bits) < 17):
                assert sda, 'controller failed to release SDA'
            bits.append(sda & sda_slave)
        sda &= sda_slave
        if scl and prev_scl and sda != prev_sda:
            if not sda:
                assert not started
                started = True
            else:
                assert started and not stopped
                stopped = True
        trace.append((scl, sda, int(bool(b.oe & 1)), 1-sda_slave))
        b.d.uio_in.value = 252 | scl << 1 | sda
        prev_scl, prev_sda = scl, sda
        if not b.status & 64:
            break
    await b.done()
    assert started and stopped and b.oe == 0
    expected = [int(x) for x in f'{addr:08b}'] + [int(nack == 8)]
    if nack != 8:
        expected += [int(x) for x in f'{payload:08b}'] + [int(read or nack == 17)]
    assert bits == expected + [0], f"I2C bus bits {bits} expected {expected} plus STOP"  # final SCL rise sets up STOP
    period = 50000 // rate
    assert all(y-x >= period for x, y in zip(rises, rises[1:]))
    assert rises[3]-rises[2] == period + stretch
    await b.cmd(2, 2)
    assert await b.read(0) == int(nack == 8)
    if nack != 8:
        await b.cmd(2, 3)
        assert await b.read(0) == (payload if read else int(nack == 17))
    if stretch and read:
        export('i2c', 'SCL SDA Controller_low Target_low', trace)


@cocotb.test()
async def i2c(dut):
    b = await setup(dut)
    for rate in (100, 400):
        for read in (False, True):
            await i2c_transfer(b, rate, read, stretch=37 if rate == 400 else 0)
    await i2c_transfer(b, 400, False, nack=8)
    await i2c_transfer(b, 100, False, nack=17)
    await b.load(program('i2c_400_write'), [0xa4, 0x11])
    dut.uio_in.value = 0xfd  # SCL stuck low
    await b.start()
    await b.done(4200, 4)
    assert b.oe == 0 and await b.read(2) == 2 and await b.read(5, 3) == 4095


@cocotb.test()
async def serial_edges(dut):
    b = await setup(dut)
    await b.load(program('uart_pair'), [0xa5, 0x3c])
    await b.start()
    await b.tick(437)
    trace = []
    for byte in (0xa5, 0x3c):
        await check_tx(b, byte, 434, trace)
    export('uart', 'TX', trace)
    await b.done()
    for byte, period, stop in [(0x81, 429, 1), (0x37, 439, 1), (0x54, 434, 0)]:
        dut.uio_in.value = 255
        await b.load(program('uart_rx'))
        await b.start()
        await b.tick(11)
        for bit in [0] + [(byte >> i) & 1 for i in range(8)] + [stop]:
            await Timer(3, unit='ns')  # transition away from clock edges
            dut.uio_in.value = 251 | bit << 2
            await b.tick(period)
        await b.done()
        assert b.oe == 16 and b.drive == 16 * (1-stop)
        await b.cmd(2, 1)
        assert await b.read(0) == (byte if stop else 0)


@cocotb.test()
async def latency(dut):
    b = await setup(dut)
    dut.uio_in.value = 0
    await b.load(program('pulse'))
    for width in (1, 2, 17, 30, 31, 32, 33, 257, 4096):
        await b.start()
        await b.tick(6)
        await Timer(4, unit='ns')
        dut.uio_in.value = 32
        await b.tick(width)
        await Timer(4, unit='ns')
        dut.uio_in.value = 0
        await b.done()
        assert await b.read(5, 3) == width - 1
        assert b.oe == 192 and b.drive == (128 if width >= 32 else 64), f"pulse width {width}"
    await b.start()
    await b.tick(6)
    dut.uio_in.value = 32
    await b.done(4150, 4)
    assert b.oe == 0 and await b.read(2) == 3


@cocotb.test()
async def controls(dut):
    b = await setup(dut)
    for image in ([], [0xf00000], [0x100018], [0x600000], [0x500000],
                  [0x70003f], [0xc00000], [0xc00000] * 64):
        await b.load(image)
        await b.cmd(5)
        await b.done(90, 1 if not image else (2 if image[-1] in (0x70003f, 0xc00000) else 3))
        assert b.oe == 0
        if len(image) == 64:
            assert await b.read(2) == 64
    await b.load([0] * 64)
    await b.cmd(1, 0)
    await b.done(fault=1)
    await b.load([0])
    await b.cmd(1, 10)
    assert b.status & 16
    await b.cmd(5)
    await b.done(fault=1)
    await b.load(assemble('pin 0 1 @4096\njmp 0'))
    await b.start()
    await b.tick(10)
    await b.cmd(1, 1)
    await b.cmd(3, 10)
    await b.cmd(5)
    assert await b.read(12) == 2 and not b.status & 16
    assert await b.read(0) == 0 and b.oe == 1
    await b.cmd(0)
    assert b.oe == 0 and not b.status & 0x70
    assert await b.read(12) == 0
    await b.load(assemble('pin 7 1\njmp 0'))
    await b.start()
    await b.tick(5)
    assert b.oe == 128
    dut.ena.value = 0
    await b.tick(2)
    assert b.oe == b.status == 0
    await b.reset()
    await b.load(assemble('pin 2 1\njmp 0'))
    await b.start()
    await b.tick(5)
    await b.reset()
    assert await b.read(12) == 0


@cocotb.test()
async def datapath(dut):
    b = await setup(dut)
    image = assemble('''imm 0xa6
        out 5 msb pp
        out 6 msb pp
        bus 0x40 @3
        jmp end
        pin 7 1
        end: halt''')
    await b.load(image)
    await b.start()
    await b.tick(3)
    assert (b.oe, b.drive) == (96, 32)
    await b.tick()
    assert (b.oe, b.drive) == (96, 64)
    await b.done()
    assert (b.oe, b.drive) == (96, 64)
    # Raw CLI stream from reset, then read back every byte.
    await b.reset()
    data = [(index * 29 + 7) % 256 for index in range(16)]
    for raw in commands([0], data):
        dut.ui_in.value = raw
        await b.tick(3)
        assert (b.status ^ raw) & 128
        await b.tick()
        assert not (b.status ^ raw) & 128
    await b.done()
    for index, expected in enumerate(data):
        await b.cmd(2, index)
        assert await b.read(0) == expected


@cocotb.test()
async def random_edges(dut):
    """Generate legal instruction sequences and a separate pin-level timeline."""
    from random import Random
    rng = Random(0x5a13)
    b = await setup(dut)
    for trial in range(24):
        lines, timeline = [], []
        enables = [False] * 8
        values = [0] * 8
        tx = '00000000'
        for _ in range(28):
            action = rng.choice(['pin', 'pin', 'imm', 'out', 'bus', 'delay'])
            pin = rng.randrange(8)
            duration = rng.randint(1, 9)
            if action == 'pin':
                level = rng.choice('01z')
                enables[pin] = level != 'z'
                values[pin] = int(level == '1')
                line = f'pin {pin} {level}'
            elif action == 'imm':
                byte = rng.randrange(256)
                tx = f'{byte:08b}'
                line = f'imm {byte}'
            elif action == 'out':
                order = rng.choice(['lsb', 'msb'])
                style = rng.choice(['pp', 'od'])
                if order == 'lsb':
                    bit, tx = int(tx[-1]), '0' + tx[:-1]
                else:
                    bit, tx = int(tx[0]), tx[1:] + '0'
                enables[pin] = style == 'pp' or not bit
                values[pin] = bit if style == 'pp' else 0
                line = f'out {pin} {order} {style}'
            elif action == 'bus':
                byte = rng.randrange(256)
                values = list(map(int, reversed(f'{byte:08b}')))
                line = f'bus {byte}'
            else:
                line = 'delay'
            lines.append(f'{line} @{duration}')
            enable = sum(on << p for p, on in enumerate(enables))
            drive = sum(v << p for p, v in enumerate(values))
            timeline.extend([(enable, drive)] * duration)
        await b.load(assemble('\n'.join(lines + ['halt'])))
        await b.start()
        for cycle, expected in enumerate(timeline):
            await b.tick()
            assert b.status & 0x60 == 0x40
            assert (b.oe, b.drive) == expected, (trial, cycle, lines)
        await b.tick()
        assert not b.status & 0x60


@cocotb.test()
async def autobaud(dut):
    """Change the source's bit time without reprogramming or selecting a mode."""
    b = await setup(dut)
    await b.load(program('autobaud'))
    for period, data in [(434, 0xb3), (868, 0x5c), (428, 0x7e), (880, 0x81)]:
        await b.start()
        await b.tick(15)
        for byte in (0x55, data):
            for bit in [0] + [(byte >> i) & 1 for i in range(8)] + [1]:
                await Timer(6, unit='ns')
                dut.uio_in.value = 251 | bit << 2
                await b.tick(period)
        await b.done()
        assert b.oe == 80 and b.drive == (64 if period > 600 else 0)
        await b.cmd(2, 1)
        assert await b.read(0) == data
    # Deliberately unsupported rate in the gap between the two ranges.
    await b.start()
    await b.tick(8)
    dut.uio_in.value = 251
    await b.tick(625)
    dut.uio_in.value = 255
    await b.done()
    assert b.drive == 16 and await b.read(5, 3) == 624
