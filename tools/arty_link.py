"""Prepare the Arty wire demo or replay it on an explicitly selected Pi host."""
import argparse
from contextlib import contextmanager
from pathlib import Path
from time import sleep
import zlib

from demo import demo
from omega import frame, image

BUILD=Path(__file__).resolve().parents[1]/'build'
DATA=bytes.fromhex('00ff55aa8101fd73')
# Wait up to about 2.68 seconds for the host to switch from SPI to USB.
# The wake byte is separate from the timing-critical 0x55 training byte.
WAKE="""scale 10
count 5
wake: seek 4 0 16
seek 4 1 16
loop wake
scale 0
"""

def frames():
    programs,cfg=demo('burst')
    for i in programs:
        programs[i]=WAKE+programs[i]
    return [frame('abort')]+image(programs,cfg)

def checksum(data):
    def reverse(v,n):
        return int(f'{v:0{n}b}'[::-1],2)
    return reverse(zlib.crc32(bytes(reverse(b,8) for b in data))^0xffffffff,32)

def expected(data,inject):
    observed=bytearray(data)
    if inject:
        observed[2]^=0x10  # index 19, MSB first
    return checksum(data),checksum(observed)

def prepare():
    BUILD.mkdir(exist_ok=True)
    words=frames()
    (BUILD/'link.hex').write_text(''.join(f'{w:012x}\n' for w in words))
    (BUILD/'link.vh').write_text(f'localparam integer NFRAMES={len(words)};\n')
    print(f'{len(words)} SPI frames, one wake byte, one training byte, eight payload bytes')

@contextmanager
def open_link(port):
    # No Pi or serial dependencies are needed for generation or simulation.
    from gpiozero import DigitalOutputDevice
    import serial
    import spidev
    spi=spidev.SpiDev()
    def send(word):
        tx=list(word.to_bytes(6,'big'))
        rx=int.from_bytes(spi.xfer2(tx),'big')
        if rx>>32!=0x4f4d:
            raise RuntimeError(f'Invalid SPI reply header {rx:012x}')
        return rx & 0xffffffff
    def read(lane,index):
        send(frame('read',lane,index))
        return send(frame('nop'))
    words=frames()
    with DigitalOutputDevice(19,initial_value=False) as arm, \
         DigitalOutputDevice(21,initial_value=False) as fault, \
         serial.Serial(port,115200,timeout=1,write_timeout=1) as uart:
        try:
            spi.open(0,0)
            spi.mode=0
            spi.max_speed_hz=500000
            def exchange(data, inject, baud=115200):
                if len(data)!=8:
                    raise ValueError('Require eight data bytes')
                arm.off()
                try:
                    uart.baudrate=baud
                    fault.value=inject
                    sleep(0.002)
                    arm.on()
                    sleep(0.002)
                    for w in words:
                        send(w)
                    if uart.write(bytes([0x55,0x55])+data)!=10:
                        raise RuntimeError('Short USB write')
                    uart.flush()
                    sleep(0.025)
                    return read(0,0), read(2,7), read(3,7)
                finally:
                    arm.off()
            yield exchange
        finally:
            arm.off()
            fault.off()
            spi.close()

def validate(data,inject,reply):
    status,source,returned=reply
    if (status & 0xffffff7f)!=0x10 or (source,returned)!=expected(data,inject):
        raise RuntimeError(f'Unexpected status {status:08x} or CRCs {source:08x}, {returned:08x}')


def replay(port,data):
    with open_link(port) as exchange:
        for inject in (False,True,False):
            reply=exchange(data,inject)
            validate(data,inject,reply)
            status,source,returned=reply
            print(f'inject={int(inject)} status={status:08x} E2={source:08x} E3={returned:08x}')


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--pi-uart',help='Run on the wired Pi using this USB UART, SPI0 CE0 and BCM19/21')
    ap.add_argument('--data',default=DATA.hex(),help='Eight bytes in hexadecimal for live replay')
    args=ap.parse_args()
    data=bytes.fromhex(args.data)
    if len(data)!=8:
        ap.error('The burst image takes exactly eight bytes')
    if args.pi_uart:
        replay(args.pi_uart,data)
    else:
        prepare()
