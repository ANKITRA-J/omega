import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path("tools").resolve()))
from gpiozero import DigitalInputDevice, DigitalOutputDevice
import serial
import arty_link

words = arty_link.frames()
payload = bytes.fromhex("0123456789abcdef")

with (
    DigitalOutputDevice(19, initial_value=False) as arm,
    DigitalOutputDevice(21, initial_value=False) as fault,
    DigitalOutputDevice(8, initial_value=True) as cs,
    DigitalOutputDevice(11, initial_value=False) as sclk,
    DigitalOutputDevice(10, initial_value=False) as mosi,
    DigitalInputDevice(9, pull_up=False) as miso,
    serial.Serial("/dev/ttyUSB1", 115200, timeout=1, write_timeout=1) as uart,
    open("build/board/pi3-cliff-fine.jsonl", "w") as lf,
):

    def xfer6(tx):
        rx = bytearray(6)
        cs.off()
        time.sleep(0.00001)
        for bi, b in enumerate(tx):
            rb = 0
            for k in range(7, -1, -1):
                mosi.value = (b >> k) & 1
                sclk.on()
                rb = (rb << 1) | int(miso.value)
                sclk.off()
            rx[bi] = rb
        cs.on()
        return bytes(rx)

    def send(w):
        rx = int.from_bytes(xfer6(w.to_bytes(6, "big")), "big")
        if (rx >> 32) != 0x4F4D:
            raise RuntimeError(f"bad hdr {rx:012x}")
        return rx & 0xFFFFFFFF

    def read(l, i):
        send(arty_link.frame("read", l, i))
        return send(arty_link.frame("nop"))

    for baud in [500000, 576000, 600000, 625000, 650000, 750000, 921600]:
        arm.off()
        uart.baudrate = baud
        uart.reset_input_buffer()
        fault.value = False
        time.sleep(0.005)
        arm.on()
        time.sleep(0.005)
        for w in words:
            send(w)
        uart.write(bytes([0x55, 0x55]) + payload)
        uart.flush()
        time.sleep(0.05)
        st, src, ret = read(0, 0), read(2, 7), read(3, 7)
        arm.off()
        es, er = arty_link.expected(payload, False)
        ok = (st & 0xFFFFFF7F) == 0x10 and (src, ret) == (es, er)
        row = {
            "baud": baud,
            "clk_per_bit_25mhz": round(25e6 / baud, 2),
            "ok": ok,
            "status": f"0x{st:08x}",
            "src": f"0x{src:08x}",
            "ret": f"0x{ret:08x}",
        }
        print(json.dumps(row), flush=True)
        lf.write(json.dumps(row) + "\n")
