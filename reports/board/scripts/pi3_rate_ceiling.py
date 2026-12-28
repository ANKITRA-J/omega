import hashlib
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path("tools").resolve()))
from gpiozero import DigitalInputDevice, DigitalOutputDevice
import serial
import arty_link

words = arty_link.frames()
out_log = Path("build/board/pi3-rate-ceiling.jsonl")
bit_sha = hashlib.sha256(
    Path("build/arty_link/omega-arty-link.bit").read_bytes()
).hexdigest()


def emit(lf, ev, **kw):
    row = {
        "event": ev,
        "utc": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
        **kw,
    }
    s = json.dumps(row)
    print(s, flush=True)
    lf.write(s + "\n")
    lf.flush()


test_bauds = [
    4800,
    9600,
    19200,
    38400,
    57600,
    115200,
    230400,
    460800,
    500000,
    921600,
    1000000,
    1500000,
    2000000,
    3000000,
]
payload = bytes.fromhex("0123456789abcdef")

with (
    DigitalOutputDevice(19, initial_value=False) as arm,
    DigitalOutputDevice(21, initial_value=False) as fault,
    DigitalOutputDevice(8, initial_value=True) as cs,
    DigitalOutputDevice(11, initial_value=False) as sclk,
    DigitalOutputDevice(10, initial_value=False) as mosi,
    DigitalInputDevice(9, pull_up=False) as miso,
    serial.Serial("/dev/ttyUSB1", 115200, timeout=1, write_timeout=1) as uart,
    open(out_log, "w") as lf,
):

    def xfer6(tx_bytes):
        rx = bytearray(6)
        cs.off()
        time.sleep(0.00001)
        for bi in range(6):
            b = tx_bytes[bi]
            rb = 0
            for k in range(7, -1, -1):
                mosi.value = (b >> k) & 1
                sclk.on()
                rb = (rb << 1) | (1 if miso.value else 0)
                sclk.off()
            rx[bi] = rb
        cs.on()
        return bytes(rx)

    def send(word):
        rx = int.from_bytes(xfer6(word.to_bytes(6, "big")), "big")
        if (rx >> 32) != 0x4F4D:
            raise RuntimeError(f"Invalid SPI reply header {rx:012x}")
        return rx & 0xFFFFFFFF

    def read(lane, index):
        send(arty_link.frame("read", lane, index))
        return send(arty_link.frame("nop"))

    emit(
        lf,
        "start",
        board="pi3",
        fpga="xc7a35t (idcode 0x362d093)",
        bitstream_sha256=bit_sha,
        bauds=test_bauds,
        payload=payload.hex(),
    )

    arm.off()
    time.sleep(0.005)
    disarmed_reply = xfer6(arty_link.frame("nop").to_bytes(6, "big")).hex()
    emit(
        lf,
        "disarm_probe",
        arm=0,
        raw_reply=disarmed_reply,
        released=(disarmed_reply[:4] != "4f4d"),
    )

    arm.on()
    time.sleep(0.005)
    armed_reply = xfer6(arty_link.frame("nop").to_bytes(6, "big")).hex()
    emit(
        lf,
        "arm_probe",
        arm=1,
        raw_reply=armed_reply,
        header_ok=(armed_reply[:4] == "4f4d"),
    )
    arm.off()

    for baud in test_bauds:
        for mode, inject in [
            ("clean", False),
            ("flip19", True),
            ("recovery", False),
        ]:
            arm.off()
            try:
                uart.baudrate = baud
                uart.reset_input_buffer()
                fault.value = inject
                time.sleep(0.005)
                arm.on()
                time.sleep(0.005)
                for w in words:
                    send(w)
                if uart.write(bytes([0x55, 0x55]) + payload) != 10:
                    raise RuntimeError("Short USB write")
                uart.flush()
                wait_s = max(0.05, 150.0 / baud)
                time.sleep(wait_s)
                reply = (read(0, 0), read(2, 7), read(3, 7))
                exp_src, exp_ret = arty_link.expected(payload, inject)
                ok = (
                    (reply[0] & 0xFFFFFF7F) == 0x10
                    and (reply[1], reply[2]) == (exp_src, exp_ret)
                )
                emit(
                    lf,
                    "pass" if ok else "mismatch",
                    baud=baud,
                    mode=mode,
                    status=reply[0],
                    source_crc=reply[1],
                    readback_crc=reply[2],
                    exp_source_crc=exp_src,
                    exp_readback_crc=exp_ret,
                )
            except Exception as exc:
                emit(lf, "error", baud=baud, mode=mode, error=str(exc))
            finally:
                arm.off()

    time.sleep(0.005)
    final_disarmed = xfer6(arty_link.frame("nop").to_bytes(6, "big")).hex()
    emit(
        lf,
        "final_disarm",
        arm=0,
        raw_reply=final_disarmed,
        released=(final_disarmed[:4] != "4f4d"),
    )
    emit(lf, "complete")
