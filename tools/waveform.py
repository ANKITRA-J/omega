"""Render a pin trace from verification/bench/concurrency.py as a pure SVG."""
import argparse
from pathlib import Path
import csv


def render(trace):
    with trace.open() as stream:
        rows=[[int(x) for x in row] for row in list(csv.reader(stream))[1:]]
    trip=next(t for t,_,_,_,irq in rows if irq)
    release=next(t for t,_,_,oe,_ in reversed(rows) if oe&128)
    if release>=trip or trip<36:
        raise ValueError('Missing P7 low before IRQ')
    ink='#15273c'
    light='#637590'
    red='#bb351e'
    blue='#165aa8'
    teal='#047761'
    out=['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1160 660" role="img">',
         '<title>Captured digital pin activity during an E3 veto</title>',
         '<rect width="1160" height="660" rx="16" fill="#f7fafc"/>']
    def label(x,y,text,size=14,color=ink,bold=400):
        out.append(f'<text x="{x}" y="{y}" fill="{color}" font-family="system-ui,sans-serif" font-size="{size}" font-weight="{bold}">{text}</text>')
    def panel(start,end,y,channels):
        def x(t):
            return 179+(t-start)*930/(end-start)
        last=y+29*len(channels)
        for k in range(6):
            t=round(start+(end-start)*k/5)
            out.append(f'<path stroke="#dce5ed" d="M{x(t):.1f} {y-10}V{last}"/>')
            label(x(t)-12,last+18,t,12,light)
        for n,(title,col,bit,color) in enumerate(channels):
            high=y+n*29
            low=high+16
            label(30,low,title,13,color,550)
            level=lambda row: high if row[col]>>bit&1 else low
            prev=level(next(r for r in reversed(rows) if r[0]<=start))
            path=f'M179 {prev}'
            for row in rows:
                if start<row[0]<=end and level(row)!=prev:
                    prev=level(row)
                    path+=f'H{x(row[0]):.2f}V{prev}'
            out.append(f'<path stroke="{color}" stroke-width="1.8" fill="none" d="{path}H1109"/>')
        out.append(f'<path stroke="{red}" stroke-width="1.3" stroke-dasharray="3 3" d="M{x(trip):.1f} {y-15}V{last}"/>')
        label(x(trip)+7,y-12,f'IRQ {trip}',12,red,650)
    label(30,40,'Interval Ω   /   Fault during concurrent traffic',24,ink,700)
    label(30,69,'Verilator pin capture    •    Time in core clocks    •    E3 attempts an illegal high on an open-drain line',15,light)
    specs=[('P4   UART RX',1,4,blue),('P5   I²C SDA',1,5,teal),('P6   I²C SCL',1,6,teal),
           ('P3   SPI select',1,3,blue),('P1   SPI clock',1,1,blue),('P2   SPI MISO',1,2,blue),
           ('P7   enable',3,7,red),('IRQ',4,0,red)]
    panel(0,rows[-1][0],110,specs)
    label(30,410,'At the veto edge, P7 releases and the pull-up restores its high level',18,ink,650)
    panel(trip-32,trip+128,451,[specs[4],specs[5],specs[6],('P7   pad',1,7,red),specs[7]])
    label(30,642,'The paired execution compares P0–P6 levels, drive and output enables on every cycle.',14,light)
    return '\n'.join(out+['</svg>',''])


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('trace',type=Path)
    p.add_argument('svg',type=Path)
    a=p.parse_args()
    a.svg.write_text(render(a.trace))
