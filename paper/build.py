"""Build the paper offline from its checked sources. Run with Python 3.11+."""
from hashlib import sha256
from pathlib import Path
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
    fn[side](x,H-y,msg)


def paragraph(msg,y,font=BODY,size=11.6,lead=15.0,col=INK):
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
                text(x+7,y+13+n*12,s,f,9.7,"#ffffff" if not i else INK)
            x+=w
        y+=height
    box(L,y,R-L,.7,LINE)
    return y+9


def diagram(y,tag):
    if tag=="architecture":
        labels=[("Host SPI","48-bit command","CRC + seal"),("Engines 0–3","4 × 256 words","local schedules"),
                ("Output guard","14 selectors","owner + timing"),("Peripherals","8 bidirectional","6 dedicated")]
        sub=[("Token fabric","4 queues, depth 4"),("Two codecs","bit operations"),("Trace RAM","512 × 32 bits")]
    else:
        labels=[("E0   Acquire","UART training","byte + interval"),("E1   Translate","I2C controller","clock stretch"),
                ("E2   Respond","SPI target","A5 C3 25"),("E3   Inject","P7 high request","open-drain rule")]
        sub=[("Source check","Payload preserved"),("Overlap check","Both links active"),("Containment","No illegal drive")]
    for i,(name,b,d) in enumerate(labels):
        x=L+i*128
        box(x,y,120,65,PALE if i%2==0 else "#ebf0f8")
        box(x,y,120,2.5,TEAL if i%2==0 else NAVY)
        text(x+60,y+20,name,BOLD,10.6,NAVY,"mid")
        text(x+60,y+38,b,SANS,10,INK,"mid")
        text(x+60,y+52,d,SANS,10,INK,"mid")
    for i,(name,b) in enumerate(sub):
        x=L+i*170
        box(x,y+72,164,43,NAVY)
        text(x+82,y+89,name,BOLD,10,"#ffffff","mid")
        text(x+82,y+104,b,SANS,9.6,"#e1f4f1","mid")
    return y+121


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
        text(L,118,title,BOLD,20,NAVY)
        text(L,141,"ANKITRA-J    /    Tiny Tapeout    /    IHP SG13CMOS5L",SANS,10.8,TEAL)
        y=150
    else:
        size=min(23,503*23/stringWidth(title,BOLD,23))
        text(L,78,title,BOLD,size,NAVY)
        y=94
    for block in body.strip().split("\n\n"):
        if block.startswith("## "):
            text(L,y+15,block[3:],BOLD,12.4,TEAL)
            y+=22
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
            y=paragraph(caption,y,"Times-Italic",10.5,12.5,GREY)
        elif block.startswith("> "):
            y=paragraph(block[2:],y,BOLD,10.8,14,NAVY)
        elif block.startswith("$ "):
            for row in block[2:].splitlines():
                text(L+5,y+11,row,CODE,9.5,TEAL)
                y+=14
            y+=6
        elif block.startswith("["):
            y=paragraph(block,y,BODY,10.5,13)
        else:
            y=paragraph(block,y)
    start=739-10*len(keys)
    print(f"{num:2} {start-y:5.0f} pt spare   {title}")
    box(L,start,504,.7,LINE)
    text(L,start+12,"LOCAL EVIDENCE     /     SHA-256 PREFIXES     /     FULL DIGESTS IN PAPER/SOURCES.SHA256",BOLD,7.5,GREY)
    for i,key in enumerate(keys):
        text(L,start+24+i*10,key,CODE,8.2,GREY)
        text(R,start+24+i*10,pins[key][:16],CODE,8.2,TEAL,"right")
    text(L,769,"OMEGA    /    DESIGN, VERIFICATION AND HARDWARE MEASUREMENTS",SANS,7.6,GREY)
    text(R,769,f"{num:02}    /    {total}",BOLD,8.8,NAVY,"right")
    C.showPage()
    return y<=start+1


def main():
    global C
    subprocess.run([sys.executable,"docs/figures/pi3.py","--check"],cwd=ROOT,check=True)
    parts=re.split(r"^# ",(HERE/"text.md").read_text(),flags=re.M)[1:]
    sources={s for part in parts for s in part.splitlines()[1][2:].split()}
    sources.update("docs/figures/"+s+".svg" for s in ["arp","uart","usb","can","veto"])
    sources.update(["docs/figures/pi3.py","reports/final-layout.png","paper/text.md",
                    "paper/build.py","paper/vector.py","verification/board_audit.py"])
    pins={s:sha256((ROOT/s).read_bytes()).hexdigest() for s in sorted(sources)}
    manifest="".join(f"{v}  {s}\n" for s,v in pins.items())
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
    main()
