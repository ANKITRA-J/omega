"""Recompute five figures from archived hardware records. Standard library only."""
import argparse
import hashlib
import json
import sys
import zlib
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree as ET

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BOARD = ROOT / "reports/board_60mhz"
sys.path.insert(0, str(ROOT / "verification"))
from board_audit import crc

NAVY, MUTED, RULE = "#142d45", "#435e72", "#c8d6df"
TEAL, BLUE, RED = "#006f62", "#235ab0", "#ae412a"
PALE, SKY, PINK = "#dff3ed", "#e5eefb", "#fce9de"
W, H = 1080, 480


def require(ok, what):
    if not ok:
        raise ValueError(what)


def data(name, count):
    path, = BOARD.glob(f"pi3-{name}-*.jsonl")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    require(f"{digest}  {path.name}" in (BOARD/"evidence.sha256").read_text().splitlines(), path)
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    require(len(rows) == count and all(r["ok"] is True for r in rows), path)
    print(f"{name:5} {count:3} rows   {digest[:12]}")
    return rows


class Chart:
    def __init__(self, name, title, subtitle):
        self.name = name
        self.root = ET.Element("svg", xmlns="http://www.w3.org/2000/svg",
                               width=str(W), height=str(H), viewBox=f"0 0 {W} {H}")
        ET.SubElement(self.root, "title").text = title
        ET.SubElement(self.root, "desc").text = subtitle
        self.box(0, 0, W, H, "#ffffff")
        self.box(0, 0, 8, H, TEAL)
        self.text(32, 43, title, 31, NAVY, True)
        self.text(32, 78, subtitle, 21, MUTED)
        self.line(32, 98, 1048, 98)
        self.line(32, 423, 1048, 423)

    def add(self, tag, **attrs):
        return ET.SubElement(self.root, tag, {k.replace("_", "-"): str(round(v, 3)
                             if isinstance(v, float) else v) for k, v in attrs.items()})

    def text(self, x, y, value, size=20, color=NAVY, bold=False, align="start", mono=False):
        self.add("text", x=x, y=y, fill=color, font_size=size, text_anchor=align,
                 font_family="Courier, monospace" if mono else "Helvetica, Arial, sans-serif",
                 font_weight="bold" if bold else "normal").text = str(value)

    def box(self, x, y, w, h, fill):
        self.add("rect", x=x, y=y, width=w, height=h, fill=fill)

    def line(self, x1, y1, x2, y2, color=RULE, width=1.5):
        self.add("line", x1=x1, y1=y1, x2=x2, y2=y2, stroke=color, stroke_width=width)

    def wave(self, values, x, y, step, scale, color):
        points = [(x, y-scale*values[0])]
        for i, val in enumerate(values):
            points += [(x+i*step, y-scale*val), (x+(i+1)*step, y-scale*val)]
        self.add("polyline", points=" ".join(f"{a:g},{b:g}" for a, b in points),
                 fill="none", stroke=color, stroke_width=3)

    def note(self, value):
        self.text(32, 458, value, 19, MUTED)

    def export(self, check):
        path = HERE / f"{self.name}.svg"
        ET.indent(self.root)
        body = ET.tostring(self.root, encoding="utf-8") + b"\n"
        if check:
            require(path.read_bytes() == body, f"Figure differs: {path}")
        else:
            path.write_bytes(body)


def can():
    rows = data("can", 39)
    for r in rows:
        rec = r["record"]
        sent, ack, a, b = (int(rec[k], 16) for k in ("sent","ack","returned_a","returned_b"))
        n = rec["cells"]
        require(rec["cycles"] == 120*n and rec["phase"] == 0 and rec["flags"] == 1, r["name"])
        require(a == b == sent & ~ack, "wired AND")
        if r["expected_ack"]:
            require(ack == 1 << 9 and sent & ack and rec["first"] == (n-10)*120+4
                    and rec["width"] == rec["last"]-rec["first"]+1 == 120, "ACK slot")
        else:
            require(ack == rec["width"] == 0, "unexpected ACK")
    require(sum(r["expected_ack"] for r in rows) == 16, "CAN count")
    r = next(v for v in rows if v["name"] == "valid_hello")
    rec = r["record"]
    c = Chart("can", "CAN  /  Acknowledgment on the copper return path",
              f'500 kbit/s    ·    ID {r["id"]}    ·    DLC {r["dlc"]}    ·    JA3 to BCM9 to JB3    ·    60 MHz')
    x, dx = 235, 66
    c.box(x+5*dx, 107, dx, 234, PALE)
    for i in range(13):
        c.line(x+i*dx, 142, x+i*dx, 341)
    for col, label in ((2, "Final CRC cells"), (4, "DEL"), (5, "ACK"), (6, "DEL"), (9.5, "EOF excerpt")):
        c.text(x+dx*(col if col==2 else col+.5), 131, label, 17, TEAL if col==5 else MUTED, True, "middle")
    for y, label, key, color in ((195, "Sender", "sent", BLUE), (261, "ACK asserted", "ack", TEAL),
                                  (327, "Return A and B", "returned_a", NAVY)):
        c.text(32, y-10, label, 21, color, True)
        bits = f'{int(rec[key],16):0144b}'[-15:-3]
        c.wave(list(map(int,bits)), x, y, dx, 33, color)
    c.text(32, 379, f'ACK low on clocks {rec["first"]}–{rec["last"]} inclusive', 22, TEAL, True)
    c.text(1034, 379, f'{rec["width"]} clocks = 2.00 µs', 22, TEAL, True, "end")
    c.text(32, 408, "Return = sender AND (NOT ACK asserted). Both return fields sample the same wire.", 19)
    c.note("Sampled once per cell. High means 1. ACK bounds come from the separate 60 MHz counter.")
    return c


def usb_packet(v):
    a = v["capture"]
    n = a["cap_cells"]
    bits = int(a["raw_cells_hex"], 16)
    cells = [(bits >> (2*i)) & 3 for i in reversed(range(n))]
    require(a["glitch_cnt"] == a["align_err"] == 0 and not a["flags"] & 0xb0, "USB flags")
    require(n*40 == a["active_clk"] and bool(a["flags"] & 64) == bool(n), "USB duration")
    if not n:
        require(v["decoded"] is None and a["turnaround_clk"] == 0, "silent")
        return cells
    require(cells[:8] == [2,1,2,1,2,1,2,2] and cells[-3:] == [0,0,1], "SYNC/EOP")
    raw, ones = [], 1
    for prev, val in zip(cells[7:], cells[8:-3]):
        require(val in (1,2), "illegal line state")
        same = int(val == prev)
        if ones == 6:
            require(not same, "missing stuffed zero")
        else:
            raw.append(same)
        ones = ones+1 if same else 0
    require(len(raw)%8 == 0 and ones != 6, "packet length")
    pkt = bytes(sum(b<<j for j,b in enumerate(raw[i:i+8])) for i in range(0,len(raw),8))
    require(pkt[0] == int(v["decoded"]["pid"],16), "PID")
    if pkt[0] == 0x5a:
        require(len(pkt) == 1, "NAK")
    else:
        reg = 0xffff
        for b in raw[8:]:
            reg = ((reg<<1) & 0xffff) ^ (0x8005 if (reg>>15)^b else 0)
        require(reg == 0x800d and pkt[0] in (0xc3,0x4b)
                and pkt[1:-2].hex() == v["decoded"]["data_hex"], "USB DATA")
    return cells


def usb():
    rows = data("usb", 72)
    packets = {(v["image"],v["txn"]): usb_packet(v) for v in rows}
    dist = Counter(v["capture"]["turnaround_clk"] for v in rows)
    require(dist == {0:44,141:12,142:8,143:8}, "turnaround")
    c = Chart("usb", "USB low speed  /  Interrupt IN responses",
              "1.5 Mb/s    ·    40 clocks per cell    ·    Address 5, endpoint 1    ·    FPGA host peer")
    x, dx = 202, 7.55
    for i in (0,20,40,60,80,100):
        c.text(x+dx*i, 130, i, 17, MUTED, False, "middle")
        c.line(x+dx*i, 142, x+dx*i, 340)
    c.text(32, 130, "Cell index", 18, MUTED)
    for i,(name,label) in enumerate((("data0_noack","DATA0"),("data1_ack","DATA1"),("nak_1","NAK"))):
        v = next(t for t in rows if t["image"]=="addr5_ep1" and t["txn"]==name)
        cells = packets[v["image"],name]
        y = 198+70*i
        c.text(32,y-25,label,23,BLUE,True)
        c.text(32,y, f'{len(cells)} cells',18,MUTED)
        c.box(x+dx*(len(cells)-3),y-52,3*dx,58,PINK)
        c.wave(cells,x,y,dx,23,BLUE)
    c.text(32,382,"From token EOP to reply",21,NAVY,True)
    for i,t in enumerate((141,142,143)):
        x = 335+i*235
        c.box(x,356,219,39,PALE)
        c.text(x+109,382,f"{t} clk  /  {dist[t]} polls",19,TEAL,True,"middle")
    c.note("Top to bottom within each trace: K, J, SE0. Shading marks EOP. Counts cover all four images.")
    return c


def arp():
    rows = data("arp",23)
    valid = [v for v in rows if v["reply_hex"]]
    require(len(valid)==6, "ARP count")
    for v in rows:
        a = v["capture"]
        if not v["reply_hex"]:
            require(a["tx_bits"] == a["tx_clk"] == 0, "ARP silence")
            continue
        req, ans = (bytes.fromhex(v[k]) for k in ("req_hex","reply_hex"))
        for p in (req,ans):
            require(len(p)==72 and p[-4:]==zlib.crc32(p[8:-4]).to_bytes(4,"little"),"ARP FCS")
        require((a["gap_clk"],a["tx_clk"],a["tx_bits"],a["flags"])==(641,3456,576,67),"ARP timing")
        require(ans[8:14]==ans[40:46]==req[30:36] and ans[46:50]==req[36:40]
                and ans[36:40]==req[46:50] and ans[28:30]==b"\0\2","ARP addresses")
    c = Chart("arp","Ethernet  /  Request and response byte map",
              "10 Mb/s    ·    72 bytes with preamble and FCS    ·    FPGA wire peer    ·    netA_valid_0")
    req, ans = (bytes.fromhex(valid[0][k]) for k in ("req_hex","reply_hex"))
    for x, title in ((32,"Byte range"),(200,"Field"),(490,"Request"),(774,"Reply")):
        c.text(x,133,title,19,MUTED,True)
    fields = [(0,8,"Preamble + SFD"),(8,14,"Destination MAC"),(14,20,"Source MAC"),
              (20,28,"Type and format"),(28,30,"ARP opcode"),(30,36,"Sender MAC"),
              (36,40,"Sender IPv4"),(40,46,"Target MAC"),(46,50,"Target IPv4"),
              (50,68,"Padding"),(68,72,"CRC-32 / FCS")]
    for i,(a,b,label) in enumerate(fields):
        y = 161+24.5*i
        if a in (8,30,36,40,46,68):
            c.box(28,y-18,1014,24,PALE if a!=68 else SKY)
        c.text(32,y,f"{a:02d}–{b-1:02d}",19,MUTED,mono=True)
        c.text(200,y,label,19)
        for x,p in ((490,req),(774,ans)):
            value = p[a:b].hex()
            if a==50:
                value = "18 bytes" if any(p[a:b]) else "18 zero bytes"
            if b-a==4 and a!=68:
                value = ".".join(map(str,p[a:b]))
            c.text(x,y,value,19,BLUE if a==68 else NAVY,mono=True)
    c.note("Offsets start at the first preamble byte. FCS covers bytes 8–67 and is shown in transmitted octet order.")
    return c


def uart():
    rows = data("link",30)
    sweep = [r for r in rows if r["kind"]=="sweep"]
    for r in rows:
        d=bytearray.fromhex(r["data"])
        if r["status"]=="0x00000010":
            require(crc(d)==int(r["e2"],16),"link source CRC")
            if r["inject"]:
                d[2] ^= 16
            require(crc(d)==int(r["e3"],16),"link returned CRC")
        else:
            require(r["status"]=="0x9bbd0050" and r["verdict"]=="REJECT","link status")
    c = Chart("uart","UART to SPI  /  Observed rate boundary",
              "Requested rate in Mbaud    ·    17 sweep cases    ·    FT2232H UART    ·    60 MHz")
    passed=[r["baud"] for r in sweep if r["verdict"]=="PASS"]
    rejected=[r["baud"] for r in sweep if r["verdict"]=="REJECT"]
    require((max(passed),min(rejected),len(passed),len(rejected))==(1260000,1275000,13,4),"cliff")
    for i,(lo,hi,ticks) in enumerate(((0,2,[0,.5,1,1.5,2]),(1.19,1.31,[1.2,1.225,1.25,1.275,1.3]))):
        y=163+145*i
        def pos(rate):
            return 199+820*(rate-lo)/(hi-lo)
        c.text(32,y+8,"Full sweep" if not i else "Near limit",21,NAVY,True)
        c.line(199,y,1019,y)
        for t in ticks:
            c.line(pos(t),y+10,pos(t),y+18)
            c.text(pos(t),y+41,f"{t:g}",18,MUTED,False,"middle")
        c.line(pos(1.25),y-31,pos(1.25),y+12,BLUE,2)
        c.text(pos(1.25),y-39,"1.25 bound",18,BLUE,True,"middle")
        for r in sweep:
            rate=r["baud"]/1e6
            if not lo<=rate<=hi:
                continue
            x=pos(rate)
            if r["verdict"]=="PASS":
                c.add("circle",cx=x,cy=y,r=5 if not i else 8,fill=TEAL)
            else:
                c.line(x-6,y-6,x+6,y+6,RED,3)
                c.line(x+6,y-6,x-6,y+6,RED,3)
    c.text(32,397,"Circles   /   accepted through 1.260",21,TEAL,True)
    c.text(1032,397,"Crosses   /   rejected from 1.275",21,RED,True,"end")
    c.note("60 MHz / 48 clocks = 1.25 Mbaud. Divisor rounding may shift the wire rate. No scope trace was recorded.")
    return c


def veto():
    rows = data("veto",18)
    faults = [r for r in rows if r["fault"]]
    require(len(faults)==6,"veto count")
    for r in rows:
        p = r["peer"]
        require(p["i2c_data"]==r["data"] and p["spi_reply"]=="0xa5c325" and
                p["max_scl_gap"]==303 and not p["p7_forbidden_seen"],"veto payload")
        if r["fault"]:
            require(p["irq_during_i2c"] and p["irq_during_spi"] and p["irq_cycle"]==82 and
                    r["trace_word"]=="0x2c180613" and r["omega_status"]=="0x20000054","IRQ")
        else:
            require(not p["irq_seen"] and r["omega_status"]=="0x00000094","control")
    c=Chart("veto","Concurrent veto  /  Six rates, one interrupt count",
            "Clean, veto and recovery at each rate    ·    I2C-active counter    ·    60 MHz")
    c.text(32,138,"UART baud",19,MUTED,True)
    c.text(249,138,"START",18,MUTED,True,"middle")
    c.text(611,138,"IRQ",18,RED,True,"middle")
    c.text(702,138,"At IRQ",18,MUTED,True)
    c.text(940,138,"P7 violation",18,MUTED,True,"middle")
    for i,r in enumerate(faults):
        y=170+36*i
        n=r["peer"]["irq_cycle"]
        x=249+n*362/82
        c.text(32,y+6,f'{r["baud"]:,}',21,NAVY,mono=True)
        c.line(249,y,x,y,TEAL,3)
        c.add("circle",cx=249,cy=y,r=5,fill=TEAL)
        c.line(x,y-12,x,y+12,RED,4)
        c.text(x+14,y+6,n,20,RED,True)
        c.text(702,y+6,"I2C + SPI",20,NAVY)
        c.text(940,y+6,"blocked",20,TEAL,True,"middle")
    c.text(32,401,"E3  /  PC 6     ·     Cause 2     ·     Trace 0x2c180613     ·     Maximum SCL gap 303 clocks",21,NAVY,True)
    c.note("Each line spans the recorded count to IRQ. SPI overlap is a flag. The fault request time was not logged.")
    return c


if __name__ == "__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check",action="store_true",help="Compare with tracked SVG files without writing")
    args=ap.parse_args()
    for chart in (can,usb,arp,uart,veto):
        chart().export(args.check)
    print("PASS 182 records and five figures")
