"""Plot sampled port transitions. Run after make test, without graphics packages."""
import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
src = ROOT / 'build/rtl/output'
dest = ROOT / 'docs/waveforms.svg'
rows = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1160 790" width="1160" height="790">',
        '<rect width="1160" height="790" fill="#101f30" rx="16"/>',
        '<g font-family="Helvetica,Arial,sans-serif" fill="#f2f9ff">']


def label(x, y, content, size=16, color='#f2f9ff', anchor='start'):
    rows.append(f'<text x="{x}" y="{y}" font-size="{size}" text-anchor="{anchor}" fill="{color}">{content}</text>')


def panel(name, title, y0, ticks):
    with (src / (name + '.csv')).open() as f:
        reader = csv.reader(f)
        signals = next(reader)
        samples = [list(map(int, row)) for row in reader]
    axis_y = y0 + len(signals)*42 + 38
    label(30, y0, title, 20)
    label(1110, y0, f'{len(samples):,} clocks', 16, '#acbfd1', 'end')
    width = 940 / len(samples)
    for tick in range(0, len(samples)+1, ticks):
        x = round(170 + width*tick, 2)
        rows.append(f'<path d="M{x} {y0+16}V{axis_y-19}" stroke="#30475d"/>')
        label(x, axis_y, f'{tick/50:g}', 13, '#b2c8db', 'middle')
    label(30, axis_y, 'Time (µs)', 14, '#b2c8db')
    for i, signal in enumerate(signals):
        y = y0 + 47 + 42*i
        label(30, y-5, signal.replace('_low', ' low'), 16)
        path = [f'M170 {y-23*samples[0][i]}']
        for t in range(1, len(samples)):
            if samples[t][i] != samples[t-1][i]:
                path.append(f'H{170+t*width:.2f}V{y-23*samples[t][i]}')
        color = ['#6aebca','#ffcb66','#9cc7ff','#ec9ccf'][i]
        rows.append(f'<path d="{"".join(path)}H1110" stroke="{color}" fill="none" stroke-width="2.2"/>')


label(30, 43, 'Interval   /   pin captures', 26)
label(1110, 42, 'RTL simulation    •    50 MHz    •    one sample per clock', 16, '#b2c8db', 'end')
panel('uart', 'UART    0xA5 then 0x3C, one stop bit between frames', 95, 868)
panel('spi', 'SPI    mode 0, controller sends 0x93 and receives 0xB6', 234, 32)
panel('i2c', 'I²C    read 0x6D from address 0x52, with a 37-clock stretch', 501, 250)
label(30, 755, 'The last two traces show which side is pulling SDA low. Both release it for a one bit.', 16, '#b2c8db')
rows.append('</g></svg>')
dest.write_text('\n'.join(rows) + '\n')
