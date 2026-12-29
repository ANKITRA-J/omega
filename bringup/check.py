"""Run tt_host.py verbatim through machine.Pin calls on the Verilated ASIC."""
import ctypes
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import types

ROOT = Path(__file__).resolve().parents[1]


def build():
    # Extend the existing public port driver in a scratch copy. The host does
    # its own shifting and reads no internal registers via the simulation API.
    lib = ROOT/"build/tt_bringup/omega.so"
    lib.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        for pattern in ("src/*.v", "src/isa.vh", "test/sram_model/*.v",
                        "verification/bench/chip.cpp", "verification/bench/build.sh"):
            for file in ROOT.glob(pattern):
                dest = tmp/file.relative_to(ROOT)
                dest.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(file,dest)
        with (tmp/"verification/bench/chip.cpp").open("a") as f:
            f.write("""
extern "C" uint32_t advance_ui(uint8_t ui, uint32_t cycles) {
    uint32_t value=0;
    while (cycles--) value=tick(ui);
    return value;
}
""")
        with (lib.parent/"compile.log").open("w") as log:
            subprocess.run(["sh","verification/bench/build.sh"],cwd=tmp,check=True,
                           stdout=log,stderr=subprocess.STDOUT)
        shutil.copyfile(tmp/"build/competition/omega.so",lib)
    return ctypes.CDLL(str(lib))


class Pin:
    IN, OUT, PULL_DOWN = 0, 1, 2
    ui = 1
    pads = 0
    cycles = 0
    configured = set()

    def __init__(self, number, mode, pull=None, value=None):
        # Logical mock numbering. No assumption about the carrier.
        assert number not in Pin.configured and number in range(24)
        assert mode == (Pin.OUT if number < 8 else Pin.IN)
        assert pull == (Pin.PULL_DOWN if number >= 16 else None)
        Pin.configured.add(number)
        self.number = number
        if value is not None:
            self.value(value)

    def value(self, bit=None):
        if bit is not None:
            assert self.number < 8 and bit in (0,1)
            mask = 1 << self.number
            Pin.ui = (Pin.ui & ~mask) | bit << self.number
            return
        if self.number < 8:
            return Pin.ui >> self.number & 1
        if self.number < 16:
            return Pin.pads >> (self.number+8) & 1
        return Pin.pads >> (self.number-16) & 1


def main():
    if not __debug__:
        raise RuntimeError("Use ordinary Python without -O")
    lib = build()
    lib.advance_ui.argtypes = (ctypes.c_uint8,ctypes.c_uint32)
    lib.advance_ui.restype = ctypes.c_uint32
    lib.omega_reset(0)

    def sleep_us(us):
        assert us > 0
        Pin.cycles += us*60
        Pin.pads = lib.advance_ui(Pin.ui,us*60)

    sys.modules["machine"] = types.SimpleNamespace(Pin=Pin)
    time.sleep_us = sleep_us
    import tt_host
    print("Verilator | 60 MHz core | 60 clocks per modeled microsecond | external UIO low")
    tt_host.run(range(8), range(8,16), range(16,24))
    assert Pin.configured == set(range(24)) and Pin.ui == 1 and Pin.pads == 0
    print("PASS | %d clocks after reset | pins released" % Pin.cycles)


if __name__=="__main__":
    main()
