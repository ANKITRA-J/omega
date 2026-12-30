#!/usr/bin/env python3
"""Live read-only QSPI Flash test runner for omega-arty-qspi.bit on pi3.

Loads unmodified frozen Omega firmware (RDID 0x9F, READ8 0x03, and CS#-high
negative control), lets Omega talk directly to the real soldered 16 MB SPI
flash IC on the Arty A7-35T PCB via STARTUPE2, then reads Omega's own on-chip
512-word trace SRAM over the public host SPI port and decodes MOSI/SCLK/MISO/CS#!
"""
import argparse, json, time
import lgpio

CE0, MOSI, MISO, SCLK = 8, 10, 9, 11
ARM = 19


class HostSPI:
    def __init__(self):
        self.h = lgpio.gpiochip_open(0)
        for p, v in ((CE0, 1), (MOSI, 0), (SCLK, 0), (ARM, 0)):
            lgpio.gpio_claim_output(self.h, p, v)
        lgpio.gpio_claim_input(self.h, MISO)

    def close(self):
        for p in (ARM, CE0, MOSI, SCLK):
            try:
                lgpio.gpio_write(self.h, p, 0 if p != CE0 else 1)
                lgpio.gpio_free(self.h, p)
            except Exception:
                pass
        try:
            lgpio.gpio_free(self.h, MISO)
        except Exception:
            pass
        lgpio.gpiochip_close(self.h)

    def xfer_48(self, word):
        tx = word.to_bytes(6, "big")
        rx = 0
        lgpio.gpio_write(self.h, CE0, 0)
        for b in tx:
            for bit in range(7, -1, -1):
                lgpio.gpio_write(self.h, MOSI, (b >> bit) & 1)
                lgpio.gpio_write(self.h, SCLK, 1)
                rx = (rx << 1) | lgpio.gpio_read(self.h, MISO)
                lgpio.gpio_write(self.h, SCLK, 0)
        lgpio.gpio_write(self.h, MOSI, 0)
        lgpio.gpio_write(self.h, CE0, 1)
        return rx

    def read_reg(self, lane, idx):
        cmd = (0x6 << 44) | (lane << 42) | (idx << 32)
        self.xfer_48(cmd)
        return self.xfer_48(0) & 0xFFFFFFFF

    def read_trace(self, idx):
        cmd = (0x7 << 44) | (idx << 32)
        self.xfer_48(cmd)
        return self.xfer_48(0) & 0xFFFFFFFF


def decode_spi_from_trace(entries):
    # Omega trace entry low byte [7:0] = observed pads {P7..P0}:
    #   P0=MOSI, P1=SCLK, P2=MISO, P3=CS_N
    prev_sck = 0
    mosi_bits, miso_bits = [], []
    for e in entries:
        obs = e & 0xFF
        mosi, sck, miso, csn = (obs >> 0) & 1, (obs >> 1) & 1, (obs >> 2) & 1, (obs >> 3) & 1
        if prev_sck == 0 and sck == 1 and csn == 0:
            mosi_bits.append(mosi)
            miso_bits.append(miso)
        prev_sck = sck
    def to_bytes(bits):
        out = []
        for i in range(0, len(bits) - 7, 8):
            v = 0
            for k in range(8):
                v = (v << 1) | bits[i + k]
            out.append(v)
        return bytes(out)
    return to_bytes(mosi_bits), to_bytes(miso_bits), len(mosi_bits)


def run_case(spi, hex_path):
    frames = [int(ln.strip(), 16) for ln in open(hex_path) if ln.strip()]
    for w in frames:
        spi.xfer_48(w)
    time.sleep(0.05)
    status = spi.read_reg(0, 0)
    r5 = spi.read_reg(0, 5)
    wrptr = r5 & 0x1FF
    entries = [spi.read_trace(i) for i in range(wrptr)]
    mosi, miso, nbits = decode_spi_from_trace(entries)
    return {"hex": hex_path, "status": f"0x{status:08x}", "wrptr": wrptr,
            "sck_edges": nbits, "mosi_hex": mosi.hex(), "miso_hex": miso.hex()}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--log", default="qspi_real.jsonl")
    args = ap.parse_args()
    spi = HostSPI()
    try:
        lgpio.gpio_write(spi.h, ARM, 1)
        time.sleep(0.01)
        results = []
        for name in ("qspi_rdid.hex", "qspi_read8.hex", "qspi_neg_cs.hex"):
            r = run_case(spi, name)
            print(f"[{name}] status={r['status']} wrptr={r['wrptr']} edges={r['sck_edges']} mosi={r['mosi_hex']} miso={r['miso_hex']}")
            results.append(r)
        with open(args.log, "w") as f:
            for r in results:
                f.write(json.dumps(r) + "\n")
    finally:
        spi.close()


if __name__ == "__main__":
    main()
