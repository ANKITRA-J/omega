"""Emit Omega 48-bit SPI frames (one per line, including initial ABORT)."""
import argparse
from ipaddress import IPv4Address

import arp10
import can_rx
import usb_in
from omega import frame, image


def compile_link(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    modes = ap.add_subparsers(dest="protocol", required=True)
    can = modes.add_parser("can", help="CAN standard data frame RX with ACK")
    can.add_argument("--kbps", type=int, choices=[125, 250, 500], default=500)
    can.add_argument("--single", action="store_true", help="halt after the first frame")
    usb = modes.add_parser("usb", help="configured interrupt IN with two reports in hex")
    usb.add_argument("--address", type=int, default=5)
    usb.add_argument("--endpoint", type=int, default=1)
    usb.add_argument("--first", default="0001020304050607")
    usb.add_argument("--second", default="ffffffffffffffff")
    for mode in (usb, can):
        mode.add_argument("--mhz", type=int, choices=[36, 60], default=60,
                          help="60 for ASIC or 36 for the Arty bus adapter")
    arp = modes.add_parser("arp", help="single Ethernet ARP request at 60 MHz")
    arp.add_argument("--mac", default="02:00:00:00:00:01")
    arp.add_argument("--ip", default="192.0.2.1")
    args = ap.parse_args(argv)
    try:
        if args.protocol == "can":
            return can_rx.receiver(args.mhz * 1000 // args.kbps, repeat=not args.single)
        if args.protocol == "usb":
            return usb_in.endpoint(args.address, args.endpoint, bytes.fromhex(args.first),
                                   bytes.fromhex(args.second), args.mhz * 2 // 3)
        return arp10.responder(bytes.fromhex(args.mac.replace(":", "")), IPv4Address(args.ip).packed)
    except ValueError as exc:
        ap.error(str(exc))


def frames(argv=None):
    return [frame("abort"), *image(*compile_link(argv))]


if __name__ == "__main__":
    for word in frames():
        print(f"{word:012x}")
