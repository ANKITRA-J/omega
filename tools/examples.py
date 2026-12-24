"""Expand the timing arithmetic into ordinary, independently editable programs."""
from pathlib import Path

DIRECTORY = Path(__file__).resolve().parents[1] / "programs"


def spi(mode):
    idle, phase = divmod(mode, 2)
    lead = 1 - idle
    body = (f"""out 0 msb pp @14
pin 1 {lead} @3
in 2 msb @13
pin 1 {idle}""" if phase == 0 else f"""pin 1 {lead}
out 0 msb pp @15
pin 1 {idle} @3
in 2 msb @12""")
    return f"""# Mode {mode}. 16 cycles per half-period. TX r0, RX r1.
pin 3 1
pin 1 {idle}
load 0
count 8
pin 3 0 @16
bit:
{body}
loop bit
save 1 @16
pin 3 1
halt
"""


def i2c(rate, read):
    # 50 MHz. Start the high interval only once synchronized SCL goes high.
    low, high, hold = {100: (250, 250, 20), 400: (70, 55, 5)}[rate]
    up = 'pin 1 z\nwait 1 1 4096'
    # Release at t=0, wait sees high at t=3 with ideal pull-ups.
    def byte(name, reg, receiving=False):
        prepare = 'delay' if receiving else f'load {reg}'
        setup = 'pin 0 z' if receiving else 'out 0 msb od'
        sample = 'in 0 msb' if receiving else 'delay'
        return f"""{prepare}
count 8
{name}:
pin 1 0 @{hold}
{setup} @{low - hold}
{up}
{sample} @{high - 5}
loop {name}
"""

    def ack(reg, receiving=False):
        # On reads, leave SDA high on the ninth clock to terminate with NACK.
        sample = 'delay' if receiving else 'in 0 msb'
        check = 'delay' if receiving else 'if 0 1 stop'
        return f"""pin 1 0 @{hold}
pin 0 z @{low - hold}
{up}
{sample} @{high - 6}
save {reg}
{check}
"""

    return f"""# {rate} kHz nominal, single-controller {'read' if read else 'write'}. r0 = (address << 1) | {int(read)}
# r1 = write byte. r2 = address NACK. r3 = {'received byte' if read else 'data NACK'}.
pin 0 z
pin 1 z
wait 1 1 4096
wait 0 1 4096
delay @{low}
pin 0 0 @{high}
{byte('address', 0)}{ack(2)}{byte('data', 1, read)}{ack(3, read)}stop:
pin 1 0 @{hold}
pin 0 0 @{low - hold}
{up}
delay @{high}
pin 0 z @{low}
halt
"""


def generated():
    for mode in range(4):
        yield f'spi{mode}', spi(mode)
    for rate in (100, 400):
        for read in (False, True):
            yield f'i2c_{rate}_{"read" if read else "write"}', i2c(rate, read)


if __name__ == '__main__':
    for name, source in generated():
        (DIRECTORY / (name + '.asm')).write_text(source)
