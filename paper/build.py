"""Build the paper offline from its checked sources. Run with Python 3.11+."""
from hashlib import sha256
from pathlib import Path
import csv
import re
import subprocess
import sys

from reportlab.pdfgen import canvas
from reportlab.lib.colors import HexColor
from reportlab.lib.utils import simpleSplit
from reportlab.pdfbase.pdfmetrics import stringWidth
from vector import vector

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUT = HERE/"Omega.pdf"
W, H = 612, 792
L, R = 54, 558
INK, GREY, NAVY, TEAL, LINE, PALE = "#142738","#445e6c","#122e49","#006e60","#c5d4da","#ebf4f4"
BOLD, SANS, BODY, CODE = "Helvetica-Bold","Helvetica","Times-Roman","Courier"
C = None


def box(x,y,w,h,col):
    C.setFillColor(HexColor(col))
    C.rect(x,H-y-h,w,h,stroke=0,fill=1)


def text(x,y,msg,font=SANS,size=10,col=INK,side="left"):
    C.setFillColor(HexColor(col))
    C.setFont(font,size)
    fn={"left":C.drawString,"mid":C.drawCentredString,"right":C.drawRightString}
    width = stringWidth(msg, font, size)
    left = x - {"left": 0, "mid": width/2, "right": width}[side]
    if left < L-1 or left+width > R+1 or y > H-15:
        raise ValueError(f"Text outside margins: {msg}")
    fn[side](x,H-y,msg)
    if msg.startswith("[") and msg.endswith("]"):
        return
    for ref in re.finditer(r"\[(\d+)\]", msg):
        start = left + stringWidth(msg[:ref.start()], font, size)
        rect = (start, H-y-2, start+stringWidth(ref[0],font,size), H-y+size)
        C.linkRect("", "ref"+ref[1], rect, thickness=0)


def paragraph(msg,y,font=BODY,size=11.6,lead=15.5,col=INK):
    for row in simpleSplit(msg,font,size,R-L):
        text(L,y+size,row,font,size,col)
        y+=lead
    return y+8


def table(block,y):
    lines=block.splitlines()
    widths=list(map(int,lines[0][1:].split()))
    if sum(widths)!=504:
        raise ValueError(widths)
    for i,line in enumerate(lines[1:]):
        if not line.endswith("|"):
            raise ValueError(f"Missing table delimiter in {line}")
        cells=[s.strip() for s in line.strip("|").split("|")]
        if len(cells)!=len(widths):
            raise ValueError(line)
        f=BOLD if not i else SANS
        rows=[simpleSplit(s,f,9.7,w-15) for s,w in zip(cells,widths)]
        height=max(len(cell) for cell in rows)*12+9
        box(L,y,R-L,height,NAVY if not i else ("#eff5f6" if i%2 else "#ffffff"))
        x=L
        for j,(w,cell) in enumerate(zip(widths,rows)):
            for n,s in enumerate(cell):
                if stringWidth(s,f,9.7)>w-10:
                    raise ValueError(s)
                numeric = j and (len(cells) in (5, 6) or (len(cells)==4 and widths[0]==176))
                text(x+w-7 if numeric else x+7,y+13+n*12,s,f,9.7,
                     "#ffffff" if not i else INK,"right" if numeric else "left")
            x+=w
        y+=height
    box(L,y,R-L,.7,LINE)
    return y+9


def stroke(x1, y1, x2, y2, color=LINE, width=0.8):
    C.setLineWidth(width)
    C.setStrokeColor(HexColor(color))
    C.line(x1, H-y1, x2, H-y2)


def diagram(y, tag):
    if tag == "architecture":
        stages = [("Host SPI", "Load and seal"), ("Four engines", "256 words each"),
                  ("Guard", "Check request"), ("Outputs", "8 UIO + 6 fixed")]
        for i, (label, note) in enumerate(stages):
            x = L + i*130
            box(x, y+4, 114, 48, PALE if i == 2 else "#eff3f6")
            text(x+57, y+23, label, BOLD, 11, NAVY, "mid")
            text(x+57, y+39, note, SANS, 9.8, INK, "mid")
            if i:
                stroke(x-16,y+28,x-2,y+28,TEAL,1.25)
                for dy in (-3, 3):
                    stroke(x-6,y+28+dy,x-2,y+28,TEAL,1.25)
        for i, (name, note) in enumerate([("4 FIFOs","4 tokens each"),
                                           ("2 codecs","CRC and encoding"),
                                           ("Trace SRAM","512 × 32 bits")]):
            x = L + 170*i
            box(x,y+64,164,42,NAVY)
            text(x+82,y+81,name,BOLD,10,"#ffffff","mid")
            text(x+82,y+96,note,SANS,9.6,"#e1f4f1","mid")
        return y+115

    # The CSV is change-only. Carry each observed level to the next sample.
    with (ROOT/"reports/competition/concurrent.csv").open() as f:
        records = [{k:int(v) for k,v in r.items()} for r in csv.DictReader(f)]
    first, last = 2178, 2310
    def at(t):
        return L+99+394*(t-first)/(last-first)
    for t in (2189,2197,2210,2234,2253,2282,2306):
        stroke(at(t),y+17,at(t),y+138,TEAL if t==2197 else LINE)
        text(at(t), y+11, str(t), BOLD if t==2197 else SANS, 9,
             TEAL if t==2197 else GREY, "mid")
    for j,(name,key,bit) in enumerate([("P7 enable","oe",7),("IRQ","irq",0),
                                      ("SPI select","pads",3),("SPI clock","pads",1),
                                      ("I2C clock","pads",6)]):
        low = y+36+j*24
        color = TEAL if j<2 else NAVY
        text(L+5,low-2,name,BOLD,9.9,color)
        def level(t):
            rec = next(r for r in reversed(records) if r["cycle"]<=t)
            return low-13*((rec[key]>>bit)&1)
        prev = level(first)
        for t in range(first, last):
            curr = level(t+1)
            stroke(at(t),prev,at(t+1),prev,color,1.4)
            if prev != curr:
                stroke(at(t+1),prev,at(t+1),curr,color,1.4)
            prev = curr
    return y+145


def reference(block, y):
    label, rest = block.split(" ",1)
    description, url = rest.split(" | ")
    C.bookmarkPage("ref"+label[1:-1], fit="FitH", top=H-y+10)
    text(L,y+11,label,BOLD,10.5,TEAL)
    for row in simpleSplit(description,BODY,11.4,473):
        text(L+29,y+11,row,BODY,11.4)
        y+=14
    # A short clickable source avoids copying a long URL across a line break.
    host=url.split("/")[2]
    text(L+29,y+10,host,SANS,9.5,TEAL)
    C.linkURL(url,(L+29,H-y-13,L+31+stringWidth(host,SANS,9.5),H-y+1),relative=0)
    return y+18


def page(num,total,part,pins):
    title,refs,body=part.split("\n",2)
    keys=refs[2:].split()
    C.bookmarkPage(f"s{num}")
    C.addOutlineEntry(title,f"s{num}")
    text(L,32,"OMEGA    /    PROGRAMMABLE I/O",BOLD,8.7,TEAL)
    text(R,32,"ENGINEERING REPORT     •     FROZEN CORE  554737d",SANS,8.3,GREY,"right")
    box(L,43,504,.8,LINE)
    if num==1:
        text(L,87,"Omega",BOLD,40,NAVY)
        text(L,118,title,BOLD,19.8,NAVY)
        text(L,141,"ANKITRA-J    /    Tiny Tapeout    /    IHP SG13CMOS5L",SANS,10.8,TEAL)
        y=150
    else:
        size=min(23,503*23/stringWidth(title,BOLD,23))
        text(L,78,title,BOLD,size,NAVY)
        y=94
    for block in body.strip().split("\n\n"):
        if block.startswith("## "):
            text(L,y+17,block[3:],BOLD,12.5,TEAL)
            y+=25
        elif block.startswith("|"):
            y=table(block,y)
        elif block.startswith("!"):
            name,caption=block[1:].split(" ",1)
            if name in ("architecture","workload"):
                y=diagram(y,name)
            elif name=="layout":
                C.drawImage(str(ROOT/"reports/final-layout.png"),L,H-y-208,width=504,height=208,
                            preserveAspectRatio=True,mask="auto")
                y+=215
            else:
                vector(C,ROOT/"docs/figures"/(name+".svg"),L,H-y-224,504)
                y+=232
            y=paragraph(caption,y,"Times-Italic",10.9,13.3,GREY)
        elif block.startswith("> "):
            y=paragraph(block[2:],y,BOLD,10.8,14,NAVY)
        elif block.startswith("$ "):
            for row in block[2:].splitlines():
                text(L+5,y+11,row,CODE,9.5,TEAL)
                y+=14
            y+=6
        elif block.startswith("["):
            y=reference(block,y)
        else:
            y=paragraph(block,y)
    start=734
    print(f"{num:2} {start-y:5.0f} pt spare   {title}")
    box(L,start,504,.7,LINE)
    text(L,start+14,"Evidence",BOLD,8.8,TEAL)
    text(L+48,start+14,keys[0],CODE,8.5,GREY)
    text(R,start+14,"SHA-256  "+pins[keys[0]][:16],CODE,8.6,GREY,"right")
    text(L,767,"Full sources and checks    /    paper/AUDIT.md",SANS,8.8,GREY)
    text(R,767,f"{num:02}    /    {total}",BOLD,9.3,NAVY,"right")
    C.showPage()
    return y<=start-2


def inventory():
    parts=re.split(r"^# ",(HERE/"text.md").read_text(),flags=re.M)[1:]
    sources={s for part in parts for s in part.splitlines()[1][2:].split()}
    sources.update("docs/figures/"+s+".svg" for s in ["arp","uart","usb","can","veto"])
    sources.update(["docs/figures/pi3.py","reports/final-layout.png","paper/text.md",
                    "paper/build.py","paper/vector.py","verification/board_audit.py",
                    "paper/check.py","paper/render.py","paper/Makefile","paper/audit.py",
                    "paper/AUDIT.md","paper/README.md","docs/arty.md",
                    "verification/bench/audit_results.py",
                    "verification/priority3/results.py","reports/board_links/README.md",
                    "reports/board/evidence.sha256","reports/board_60mhz/xdc/arty_link.xdc",
                    "reports/board_60mhz/scripts/pi3_can_60.py","reports/board_60mhz/scripts/pi3_arp_60.py"])
    sources.update(str(f.relative_to(ROOT)) for f in (ROOT/"reports/board_60mhz/timing").glob("*_timing_*.rpt"))
    sources.update(str(f.relative_to(ROOT)) for f in (ROOT/"reports/competition").glob("containment-*.log"))
    pins={s:sha256((ROOT/s).read_bytes()).hexdigest() for s in sorted(sources)}
    manifest="".join(f"{v}  {s}\n" for s,v in pins.items())
    return parts,pins,manifest


def main():
    global C
    subprocess.run([sys.executable,"docs/figures/pi3.py","--check"],cwd=ROOT,check=True)
    parts,pins,manifest = inventory()
    if (HERE/"sources.sha256").read_text()!=manifest:
        raise ValueError("Source digest mismatch, review changed evidence")
    import io
    buffer=io.BytesIO()
    C=canvas.Canvas(buffer,pagesize=(W,H),pageCompression=1,invariant=1)
    C.setTitle("Omega: Timing and fault containment in programmable I/O")
    C.setAuthor("ANKITRA-J")
    C.setSubject("Cycle-level verification, extracted timing and Arty A7 measurements")
    valid=[page(i,len(parts),p,pins) for i,p in enumerate(parts,1)]
    C.save()
    if not all(valid):
        raise ValueError("Page overflow")
    OUT.write_bytes(buffer.getvalue())


if __name__=="__main__":
    import os
    os.chdir(ROOT)
    ROOT = Path(".")
    main()
