"""Locate PSM-0043 boxes inside the five placed SRAMs. This diagnostic cannot sign off connectivity."""
import json,os,re,sys
from pathlib import Path
import klayout.db as k

root=Path(__file__).resolve().parents[1]
macros=json.loads((root/'src/config.json').read_text())['MACROS']
gds=Path(os.environ['PDK_ROOT'])/'ihp-sg13cmos5l/libs.ref/sg13cmos5l_sram/gds'
instances={}
for name,macro in macros.items():
    layout=k.Layout()
    layout.read(str(gds/(name+'.gds')))
    cell=layout.top_cell()
    region=k.Region(cell.begin_shapes_rec(layout.layer(50,0))).merged()
    if region.is_empty(): raise ValueError('empty Metal4')
    dbu=layout.dbu
    for instance,place in macro['instances'].items():
        instances[instance]=(place,region,dbu,cell.bbox().height()*dbu,layout)

lines=[s for s in Path(sys.argv[1]).read_text().splitlines() if 'PSM-0043' in s]
hits=0
if not lines: sys.exit('No PSM-0043 warnings to analyze')
for s in lines:
    match=re.search(r'instance (\w+) at \(([\d.]+)um, ([\d.]+)um\) - \(([\d.]+)um, ([\d.]+)um\), layer: Metal4',s)
    if not match: sys.exit('Unexpected warning '+s)
    n,x,y,x2,y2=match.groups()
    place,region,dbu,h,layout=instances[n]
    dx,dy=place['location']
    a,b=float(y)-dy,float(y2)-dy
    if place['orientation']=='FS': a,b=h-b,h-a
    elif place['orientation']!='N': sys.exit('Unsupported orientation')
    rect=k.Box(*(round(p/dbu) for p in (float(x)-dx,a,float(x2)-dx,b)))
    if not (region & k.Region(rect)).is_empty():
        print('Metal present in reported box',s)
        hits+=1
print(f'{len(lines)} flagged boxes, {hits} intersections with SRAM GDS layer 50/0')
print('Diagnostic only. Check the routed top-level nets and run independent DRC and LVS.')
sys.exit(1 if hits else 0)
