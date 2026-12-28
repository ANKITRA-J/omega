"""Render the vector primitives in docs/figures directly into the PDF."""
from xml.etree import ElementTree as ET
from reportlab.lib.colors import HexColor


def vector(c, path, x, y, w):
    root=ET.parse(path).getroot()
    k=w/float(root.get("width"))
    h=float(root.get("height"))
    c.saveState()
    c.translate(x,y)
    c.scale(k,k)
    for element in root:
        tag=element.tag.split("}")[-1]
        a=element.attrib
        def at(name):
            return float(a[name])
        if tag in ("title","desc"):
            continue
        if a.get("fill","none")!="none":
            c.setFillColor(HexColor(a["fill"]))
        if "stroke" in a:
            c.setStrokeColor(HexColor(a["stroke"]))
            c.setLineWidth(at("stroke-width"))
        if tag=="rect":
            c.rect(at("x"),h-at("y")-at("height"),at("width"),at("height"),0,1)
        elif tag=="line":
            c.line(at("x1"),h-at("y1"),at("x2"),h-at("y2"))
        elif tag=="circle":
            c.circle(at("cx"),h-at("cy"),at("r"),0,1)
        elif tag=="polyline":
            points=[tuple(map(float,p.split(","))) for p in a["points"].split()]
            p=c.beginPath()
            p.moveTo(points[0][0],h-points[0][1])
            for u,v in points[1:]:
                p.lineTo(u,h-v)
            c.drawPath(p)
        elif tag=="text":
            font=a["font-family"].split(",")[0]+("-Bold" if a["font-weight"]=="bold" else "")
            c.setFont(font,at("font-size"))
            method={"middle":c.drawCentredString,"end":c.drawRightString,"start":c.drawString}
            method[a["text-anchor"]](at("x"),h-at("y"),element.text)
        else:
            raise ValueError(tag)
    c.restoreState()
