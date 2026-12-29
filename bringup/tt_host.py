"""Omega self-test for RP2040 MicroPython. Supply carrier GPIOs in TT bit order."""
from machine import Pin
from time import sleep_us


def check(name, got, want):
    if got != want:
        raise RuntimeError("%s got %x expected %x" % (name, got, want))


class Host:
    def __init__(self, ui, uo, uio):
        if [len(x) for x in (ui, uo, uio)] != [8, 8, 8]:
            raise ValueError("Pass three ordered banks of eight GPIO numbers")
        if len(set(list(ui) + list(uo) + list(uio))) != 24:
            raise ValueError("GPIO numbers must be unique")
        self.outputs = [Pin(ui[i], Pin.OUT, value=int(i == 0)) for i in range(8)]
        self.cs, self.sclk, self.mosi, self.abort = self.outputs[:4]
        self.inputs = [Pin(i, Pin.IN) for i in uo]
        self.miso, self.fault = self.inputs[:2]
        self.pads = [Pin(i, Pin.IN, Pin.PULL_DOWN) for i in uio]
        self.clear()

    def clear(self):
        self.cs.value(1)
        self.sclk.value(0)
        self.mosi.value(0)
        self.abort.value(1)
        sleep_us(2)
        self.abort.value(0)
        sleep_us(2)
        self.crc = 0xffffffff

    def frame(self, cmd, data=0, index=0, lane=0):
        packet = (cmd << 44) | (lane << 42) | (index << 32) | data
        reply = 0
        self.cs.value(0)
        for k in range(47, -1, -1):
            bit = (packet >> k) & 1
            self.mosi.value(bit)
            sleep_us(1)
            reply = (reply << 1) | self.miso.value()
            self.sclk.value(1)
            sleep_us(1)
            self.sclk.value(0)
            if cmd in (1, 2):
                feedback = (self.crc >> 31) ^ bit
                self.crc = (self.crc << 1) & 0xffffffff
                if feedback:
                    self.crc ^= 0x04c11db7
        sleep_us(1)
        self.cs.value(1)
        sleep_us(1)
        check("signature", reply >> 32, 0x4f4d)
        return reply & 0xffffffff

    def read(self, index=0, lane=0, trace=False):
        self.frame(7 if trace else 6, index=index, lane=lane)
        return self.frame(0)

    def launch(self, programs, config=(), pause=0):
        self.clear()
        mask = 0
        for lane in programs:
            mask |= 1 << lane
            for pc, word in enumerate(programs[lane]):
                self.frame(1, word, pc, lane)
        for addr, data in config:
            self.frame(2, data, addr)
        check("image digest", self.read(6), self.crc)
        self.frame(3, self.crc)
        check("seal", self.read(), 0x10)
        self.frame(8, pause)
        self.frame(4, mask)
        sleep_us(100)

    def stopped(self):
        check("halt", self.read() & ~0x80, 0x10)
        check("fault", self.fault.value(), 0)
        check("release", self.read(8), 0)

    def loader(self):
        check("initial status", self.read(), 0)
        self.frame(1, 0)
        check("loader digest", self.read(6), self.crc)
        self.frame(3, self.crc ^ 1)
        check("bad CRC", self.read(), 0x20)
        check("loader fault", self.fault.value(), 1)
        self.frame(4, 1)
        check("bad image blocked", self.read(), 0x20)
        print("PASS signature 4f4d, bad CRC-32 rejected, RUN blocked")

    def banks(self):
        # Exercise each address via instruction fetch and DEBUG single steps.
        programs = {}
        for lane in range(4):
            programs[lane] = [0x4000 | ((i + lane*61) & 255) for i in range(255)] + [0]
        self.launch(programs, pause=15)
        for lane in range(4):
            check("length", self.read(5, lane) >> 9, 256)
        for i in range(255):
            self.frame(8, 0xff)
            for lane in range(4):
                state = self.read(1, lane)
                check("PC", state >> 24, i+1)
                check("TX", (state >> 8) & 255, (i + lane*61) & 255)
        self.frame(8)
        self.stopped()
        print("PASS SRAM 4 x (255 IMM readbacks + HALT)")

    def queue(self, dst):
        src = (dst + 1) % 4
        values = [0x80 + dst*16 + i for i in range(5)]
        send = []
        for v in values:
            send.extend([0x4000 | v, 0xa040 | (dst << 10)])
        self.launch({src: send + [0], dst: [0xb000]*5 + [0]}, pause=15)
        push, pop = 16 << src, 16 << dst

        def fill(n):
            check("occupancy", (self.read(4) >> 16) & 0xfff, n << (3*dst))

        for _ in range(10):
            self.frame(8, 15 | push)
        fill(4)
        check("fifth blocked", self.read(1, src) >> 24, 9)
        # Registered credit. Pop on full cannot grant a simultaneous PUT.
        self.frame(8, 15 | pop | push)
        fill(3)
        check("full edge", self.read(1, src) >> 24, 9)
        check("first", self.read(1, dst) & 255, values[0])
        self.frame(8, 15 | push)
        fill(4)
        check("retried", self.read(1, src) >> 24, 10)
        for i in range(1, 5):
            self.frame(8, 15 | pop)
            check("payload", self.read(1, dst) & 255, values[i])
            fill(4-i)
        self.frame(8)
        self.stopped()
        print("PASS Q%d full, simultaneous pop, credit retry, FIFO 5/5" % dst)

    def ring(self):
        low, high = 0x1000, 0x1040
        self.launch({0: [0x50ff, low, high, 0x6001, low, high, low, 0]}, [(0, 8)])
        self.stopped()
        check("wrapped", self.read(), 0x90)
        ptr = self.read(5) & 511
        check("ring pointer", ptr, 1)
        # With pull-downs the initial low does not create an edge. The
        # newest entry is HALT. Check every retained transition across wrap.
        check("stop PC", (self.read(0, trace=True) >> 18) & 255, 7)
        for i in range(1, 512):
            check("ring", self.read(i, trace=True) & 255, (i+1) & 1)
        print("PASS trace wrap, next 1, HALT and 511 retained transitions")

    def codec(self):
        code = []
        for byte in b"123456789":
            code.extend([0x4000 | byte] + [0xf000]*8)
        self.launch({0: code + [0]}, [(40, 4), (41, 0x10210000), (42, 0xffff0000)])
        self.stopped()
        check("CRC-16", self.read(7), 0x29b10000)
        print("PASS CRC-16/CCITT-FALSE 123456789 = 29b1")

    def guards(self):
        low, high, z = 0x1000, 0x1040, 0x1080
        cases = ((9, [low], 0), (4, [high], 0), (8 | (2 << 4), [low+7], 1),
                 (8 | (4 << 16), [low, high], 1),
                 (8 | (5 << 20), [low, z, low], 2), (0, [1], 0))
        for cause, (rule, code, pc) in enumerate(cases, 1):
            cfg = [(16, 0x81000000)] if cause == 6 else [(0, rule)]
            self.launch({0: code + [0]}, cfg)
            status = self.read()
            check("veto", status, (cause << 16) | 0x50)
            check("IRQ", self.fault.value(), 1)
            check("release", self.read(8), 0)
            trace = self.read((self.read(5)-1) & 511, trace=True)
            check("cause/lane/PC", trace >> 18, (cause << 10) | pc)
            print("PASS veto %d status %08x trace %08x released" % (cause, status, trace))


def run(ui, uo, uio):
    host = Host(ui, uo, uio)
    try:
        host.loader()
        host.banks()
        for dst in range(4):
            host.queue(dst)
        host.ring()
        host.codec()
        host.guards()
    finally:
        host.clear()
    check("final status", host.read(), 0)
    check("final IRQ", host.fault.value(), 0)
    print("PASS abort and recovery")
