"""Drive the routed design's source wrapper and FPGA RAMs in Icarus via JA and JD."""
from pathlib import Path
import subprocess

from links import can_frame, in_token, usb_wire, usb_decode
from pins import ROOT
from link_image import frames
import arty_bus


class MockHost:
    """Check the Pi driver's GPIO transcript, including disarm after a failed load."""
    def __init__(self, usb, words, fail):
        self.usb = usb
        self.expected = iter([*words, 0x600000000000, 0])
        self.pins = {}
        self.signature = 0 if fail else 0x4f4d
        self.closed = False

    def gpiochip_open(self, index):
        assert index == 0
        return 1

    def gpio_claim_output(self, chip, pin, level):
        self.pins[pin] = level

    def gpio_claim_input(self, chip, pin):
        assert pin == 9

    def gpio_write(self, chip, pin, level):
        self.pins[pin] = level
        if pin == 8:
            assert self.pins[19] and self.pins[21] == self.usb and not self.pins[11]
            if not level:
                self.bits = []
            else:
                assert len(self.bits) == 48
                assert int("".join(self.bits), 2) == next(self.expected)
        if pin == 11 and level:
            assert not self.pins[8]
            self.bits.append(str(self.pins[10]))

    def gpio_read(self, chip, pin):
        assert pin == 9 and self.pins[11]
        reply = (self.signature << 32) | (0x1f if self.usb else 0x13)
        return (reply >> (48-len(self.bits))) & 1

    def gpiochip_close(self, chip):
        assert not self.pins[19]
        self.closed = True


def check_host(boot, usb):
    for fail in (False, True):
        host = MockHost(usb, boot, fail)
        try:
            arty_bus.load(host, boot, usb, 0)
        except RuntimeError as error:
            assert fail and "Bad SPI signature" in str(error)
        else:
            assert not fail and not list(host.expected)
        assert host.closed


def simulate(mode, stimulus):
    work = ROOT / "build" / "competition" / ("bus-" + mode)
    work.mkdir(exist_ok=True, parents=True)
    boot = frames([mode, "--mhz", "36"])
    check_host(boot, mode == "usb")
    (work/"boot.hex").write_text("".join(f"{w:012x}\n" for w in boot))
    (work/"stimulus.hex").write_text("".join(f"{v:x}\n" for v in stimulus))
    sources = [ROOT/"fpga"/name for name in ("sram.v", "arty_clock.v", "arty_bus.v")]
    subprocess.run(["iverilog", "-g2012", "-DSIM", "-I", ROOT/"src", "-s", "bus_tb",
                    f"-DUSB={int(mode=='usb')}", f"-DNFRAMES={len(boot)}",
                    f"-DCYCLES={len(stimulus)}", "-o", "run.vvp",
                    *sorted((ROOT/"src").glob("*.v")), *sources,
                    ROOT/"verification/bench/bus_tb.v"], cwd=work, check=True)
    run = subprocess.run(["vvp", "run.vvp"], cwd=work, timeout=90, capture_output=True, text=True)
    if run.returncode:
        raise RuntimeError(run.stdout + run.stderr)
    values = [int(v, 16) for v in (work/"capture.hex").read_text().splitlines()]
    assert len(values) == len(stimulus)
    print(f"Arty bus {mode} SPI words={len(boot)} JD samples={len(values)} mock GPIO load/disarm PASS")
    return values


def can():
    stimulus = [5]*120
    ack = []
    bits = ""
    for flip in (0, 1, 0):
        raw, wire, _ = can_frame(0x12f, bytes.fromhex("00ffff55aabb0000"), flip=flip)
        bits += raw
        if not flip:
            slot = len(stimulus)+(len(wire)+1)*72
            ack.extend(range(slot, slot+72))
        for b in wire + ("1"*13 if flip else "10"+"1"*11):
            stimulus.extend([4+int(b)]*72)
    values = simulate("can", stimulus)
    assert [i for i, v in enumerate(values) if not v & 2] == ack
    assert "".join(str((v >> 2) & 1) for i, v in enumerate(values)
                   if v & 8 and not values[i-1] & 8) == bits
    print("CAN JD 500 kbit/s payload strobe, ACK, CRC rejection and recovery PASS")


def usb():
    stimulus = []

    def send(packet):
        stimulus.extend(4+v for v in usb_wire(packet, 24))
    polls = []
    for handshake in (False, True, True, False):
        stimulus.extend([0]*1000)
        send(in_token(5, 1))
        polls.append(len(stimulus))
        # For these fixed vectors, 99 and 110 cells from SYNC through EOP.
        # Keep a gap of about three bit times after release before ACK.
        if handshake:
            cells = 99 if len(polls) == 2 else 110
            stimulus.extend([0]*(60+24*cells+72))
            send(b"\xd2")
        else:
            stimulus.extend([0]*3000)
    stimulus.extend([0]*1000)
    values = simulate("usb", stimulus)
    expected = [(0xc3, bytes(range(8))), (0xc3, bytes(range(8))),
                (0x4b, b"\xff"*8), (0x5a, None)]
    for start, end, packet in zip(polls, polls[1:]+[len(values)], expected):
        active = [i for i in range(start, end) if values[i] & 4]
        assert 24 <= active[0] - start <= 132
        assert active == list(range(active[0], active[-1]+1))
        assert usb_decode([values[i] & 3 for i in active], 24) == packet
    assert values[-1] == 9  # exhausted, TX disabled, idle J
    print("USB JD low-speed DATA0 retry, DATA1, ACK and NAK PASS")


if __name__ == "__main__":
    can()
    usb()
    print("PASS Arty bus digital wrapper at 36 MHz, SPI boot and disarm (Icarus)")
