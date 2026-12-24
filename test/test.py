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


async def check_tx(b, byte, period):
    for bit, level in enumerate([0] + [(byte >> i) & 1 for i in range(8)] + [1]):
        for cycle in range(period):
            assert (b.oe, b.drive & 1) == (1, level), f"TX bit {bit}, cycle {cycle}"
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
