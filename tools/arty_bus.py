"""Load the 36 MHz Arty bus adapter. GPIO access requires an explicit --pi."""
import argparse
import hashlib
import json
import time

from link_image import frames
from omega import frame

CS, MOSI, MISO, SCLK, ARM, USB = 8, 10, 9, 11, 19, 21


def load(gpio, words, usb, seconds):
    """Bit-bang mode 0. Only the peer or a separate capture can verify traffic."""
    chip = gpio.gpiochip_open(0)

    def write(pin, level):
        gpio.gpio_write(chip, pin, level)

    def send(word):
        reply = 0
        write(CS, 0)
        for i in range(47, -1, -1):
            write(MOSI, (word >> i) & 1)
            write(SCLK, 1)
            reply = (reply << 1) | gpio.gpio_read(chip, MISO)
            write(SCLK, 0)
        write(CS, 1)
        if reply >> 32 != 0x4f4d:
            raise RuntimeError(f"Bad SPI signature {reply:012x}")
        return reply & 0xffffffff

    try:
        gpio.gpio_claim_output(chip, ARM, 0)
        try:
            for pin, value in [(USB, int(usb)), (CS, 1), (SCLK, 0), (MOSI, 0)]:
                gpio.gpio_claim_output(chip, pin, value)
            gpio.gpio_claim_input(chip, MISO)
            time.sleep(0.002)
            write(ARM, 1)
            time.sleep(0.002)
            for word in words:
                send(word)
            print("RUN sent", flush=True)
            time.sleep(seconds)
            send(frame("read"))
            status = send(0)
            if status & ~0x80 != (0x1f if usb else 0x13):
                raise RuntimeError(f"Unexpected engine status {status:08x}")
            return status
        finally:
            write(ARM, 0)
    finally:
        gpio.gpiochip_close(chip)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("mode", choices=["can", "usb"])
    ap.add_argument("--kbps", type=int, choices=[125, 250, 500], help="CAN only, default 500")
    ap.add_argument("--seconds", type=float, default=1, help="time after RUN, 0.01 to 1.5")
    ap.add_argument("--pi", action="store_true", help="actively drive JA via Raspberry Pi GPIO")
    args = ap.parse_args()
    if not 0.01 <= args.seconds <= 1.5 or (args.mode == "usb" and args.kbps):
        ap.error("Use 0.01..1.5 seconds and set --kbps only with CAN")
    opts = [args.mode, "--mhz", "36"]
    if args.kbps:
        opts += ["--kbps", str(args.kbps)]
    words = frames(opts)
    binary = b"".join(w.to_bytes(6, "big") for w in words)
    print(json.dumps(dict(options=opts, words=len(words), sha256=hashlib.sha256(binary).hexdigest(),
                          gpio=args.pi, seconds=args.seconds)), flush=True)
    if args.pi:
        import lgpio
        status = load(lgpio, words, args.mode=="usb", args.seconds)
        print(f"Disarmed. Engine status 0x{status:08x}. Check the external capture separately.")


if __name__ == "__main__":
    main()
