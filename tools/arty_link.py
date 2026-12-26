"""Prepare the Arty wire demo or replay it on an explicitly selected Pi host."""
import argparse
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

def replay(port, data):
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
            for inject in (False,True,False):
                arm.off()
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
                status=read(0,0)
                actual=(read(2,7),read(3,7))
                if (status & 0xffffff7f)!=0x10 or actual!=expected(data,inject):
                    raise RuntimeError(f'Unexpected status {status:08x} or CRCs {actual}')
                print(f'inject={int(inject)} status={status:08x} E2={actual[0]:08x} E3={actual[1]:08x}')
        finally:
            arm.off()
            fault.off()
            spi.close()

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
