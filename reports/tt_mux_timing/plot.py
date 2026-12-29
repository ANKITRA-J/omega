"""Plot brackets directly from the captured timing sweep."""
import csv
from pathlib import Path


def plot(work):
    with (work/"sweep.csv").open() as f:
        rows = list(csv.DictReader(f))
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="900" height="244" viewBox="0 0 900 244">',
           '<title>Host SPI, 60 MHz core. Last passing and first failing round-trip delays</title>',
           '<rect x="0" y="0" width="900" height="244" fill="#f4f7fa"/>']
    def label(x,y,t,anchor="start",weight="normal",size=18):
        svg.append(f'<text x="{x}" y="{y}" font-family="Helvetica,Arial,sans-serif" text-anchor="{anchor}" font-size="{size}" font-weight="{weight}" fill="#173450">{t}</text>')
    label(24,32,"External delay budget   /   SPI mode 0",weight="bold",size=22)
    label(875,32,"Last pass    /    First fail    (ns)","end")
    for t in range(0,13,2):
        x = 108+44*t
        svg.append(f'<line x1="{x}" x2="{x}" y1="52" y2="195" stroke="#c2cfda" stroke-width="1"/>')
        label(x,222,str(t),"middle")
    label(875,222,"UI + UO delay (ns)","end")
    for j,name in enumerate(("slow","typ","fast")):
        samples = [r for r in rows if name in r["corner"]]
        lo = max(int(r["total_ps"]) for r in samples if r["pass"]=="1")
        hi = min(int(r["total_ps"]) for r in samples if r["pass"]=="0")
        assert hi == lo+1
        y = 74+j*50
        label(24,y+6,name.capitalize())
        svg.append(f'<rect x="108" y="{y-9}" width="{44*lo/1000}" height="18" fill="#03776e"/>')
        label(750,y+6,f"{lo/1000:.3f}","end","bold",20)
        label(875,y+6,f"{hi/1000:.3f}","end","bold",20)
    (work/"mux_budget.svg").write_text("\n".join(svg+["</svg>",""]))


if __name__=="__main__":
    plot(Path(__file__).resolve().parent)
