"""Display every latency bin, including empty adjacent clocks."""
import csv
from pathlib import Path


def plot(work):
    with (work/"latency.csv").open() as f:
        counts = {int(r["latency_clocks"]): int(r["responses"]) for r in csv.DictReader(f)}
    low, high = min(counts), max(counts)
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="900" height="244" viewBox="0 0 900 244">',
           '<title>Quote to response, RTL at 60 MHz. One observation per qualifying frame</title>',
           '<rect x="0" y="0" width="900" height="244" fill="#f4f7fa"/>']
    def label(x,y,t,anchor="start",weight="normal",size=18):
        svg.append(f'<text x="{x}" y="{y}" font-family="Helvetica,Arial,sans-serif" text-anchor="{anchor}" font-size="{size}" font-weight="{weight}" fill="#173450">{t}</text>')
    label(24,33,"Response latency   /   RTL at 60 MHz",weight="bold",size=22)
    label(875,33,"One bin per clock","end")
    step = 464/(high-low+5)
    for i in range(low-2,high+3):
        x = 24+(i-low+2.5)*step
        n = counts.get(i,0)
        h = 104*n/max(counts.values())
        svg.append(f'<rect x="{x-step*0.32}" y="{180-h}" width="{step*0.64}" height="{h}" fill="#03776e"/>')
        label(x,170-h,f"{n:,}","middle","bold")
        label(x,206,str(i),"middle")
    svg.append('<line x1="24" x2="488" y1="180" y2="180" stroke="#6d8290" stroke-width="1"/>')
    label(256,232,"Last strobe to first reply bit (clocks)","middle")
    label(535,93,f"{sum(counts.values()):,} responses",weight="bold",size=24)
    label(535,132,f"Range     {low} to {high} clocks")
    label(535,165,f"Jitter       {high-low} clocks")
    label(535,198,"Paired control and fault runs")
    (work/"latency.svg").write_text("\n".join(svg+["</svg>",""]))


if __name__=="__main__":
    plot(Path(__file__).resolve().parent)
