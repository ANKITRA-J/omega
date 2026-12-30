"""Run tt_host.py verbatim under the real MicroPython VM against Verilated RTL.

Uses a mocked machine.Pin and time.sleep_us shim wired directly to the
public 48-bit SPI port of the frozen Verilated core via MicroPython ffi.
This verifies MicroPython runtime compatibility and bring-up logic; it does
not test a physical RP2040, carrier mux delay, or fabricated silicon.
"""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]

MPY_RUNNER = """import ffi
import sys

lib_path, bringup_dir = sys.argv[1], sys.argv[2]
lib = ffi.open(lib_path)
omega_reset = lib.func("v", "omega_reset", "i")
advance_ui = lib.func("I", "advance_ui", "II")
omega_reset(0)


class Pin:
    IN, OUT, PULL_DOWN = 0, 1, 2
    ui = 1
    pads = 0
    cycles = 0
    configured = set()

    def __init__(self, number, mode, pull=None, value=None):
        assert number not in Pin.configured and number in range(24)
        assert mode == (Pin.OUT if number < 8 else Pin.IN)
        assert pull == (Pin.PULL_DOWN if number >= 16 else None)
        Pin.configured.add(number)
        self.number = number
        if value is not None:
            self.value(value)

    def value(self, bit=None):
        if bit is not None:
            assert self.number < 8 and bit in (0, 1)
            mask = 1 << self.number
            Pin.ui = (Pin.ui & ~mask) | (bit << self.number)
            return
        if self.number < 8:
            return (Pin.ui >> self.number) & 1
        if self.number < 16:
            return (Pin.pads >> (self.number + 8)) & 1
        return (Pin.pads >> (self.number - 16)) & 1


class _Mod:
    pass


def sleep_us(us):
    assert us > 0
    Pin.cycles += us * 60
    Pin.pads = advance_ui(Pin.ui, us * 60)


machine_mod = _Mod()
machine_mod.Pin = Pin
time_mod = _Mod()
time_mod.sleep_us = sleep_us

sys.modules["machine"] = machine_mod
sys.modules["time"] = time_mod
sys.path.insert(0, bringup_dir)

import tt_host
v = sys.implementation.version
print("MicroPython %d.%d.%d | Verilator | 60 MHz core | 60 clocks per modeled microsecond | external UIO low" % (v[0], v[1], v[2]))
tt_host.run(range(8), range(8, 16), range(16, 24))
assert Pin.configured == set(range(24)) and Pin.ui == 1 and Pin.pads == 0
print("PASS | %d clocks after reset | pins released" % Pin.cycles)
"""


def build():
    lib = ROOT / "build/tt_bringup_mpy/omega.so"
    lib.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        for pattern in ("src/*.v", "src/isa.vh", "test/sram_model/*.v",
                        "verification/bench/chip.cpp", "verification/bench/build.sh"):
            for file in ROOT.glob(pattern):
                dest = tmp / file.relative_to(ROOT)
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(file, dest)
        with (tmp / "verification/bench/chip.cpp").open("a") as f:
            f.write("""
extern "C" uint32_t advance_ui(uint8_t ui, uint32_t cycles) {
    uint32_t value=0;
    while (cycles--) value=tick(ui);
    return value;
}
""")
        with (lib.parent / "compile.log").open("w") as log:
            subprocess.run(["sh", "verification/bench/build.sh"], cwd=tmp, check=True,
                           stdout=log, stderr=subprocess.STDOUT)
        shutil.copyfile(tmp / "build/competition/omega.so", lib)
    return lib


def main():
    mpy = shutil.which("micropython")
    if not mpy:
        raise SystemExit("micropython not found in PATH")
    lib = build()
    with tempfile.TemporaryDirectory() as d:
        runner = Path(d) / "runner.py"
        runner.write_text(MPY_RUNNER)
        res = subprocess.run([mpy, str(runner), str(lib), str(ROOT / "bringup")],
                             check=True, text=True, capture_output=True)
    sys.stdout.write(res.stdout)
    if res.stderr:
        sys.stderr.write(res.stderr)


if __name__ == "__main__":
    main()
