"""Check real SRAM Metal4 against the placed supply stripes in a LibreLane DEF."""
import argparse
import os
import re
from pathlib import Path
import klayout.db as k

def require(ok,reason):
    if not ok:
        raise SystemExit(reason)

def read_stripes(contents):
    # This is the Tiny Tapeout vertical single-layer power-grid format.
    part=contents.split('SPECIALNETS 2 ;',1)[1].split('END SPECIALNETS',1)[0]
    result={}
    for name,data in re.findall(r'\s+- (VPWR|VGND) (.*?);',part,re.S):
        region=k.Region()
        for line in data.splitlines():
            if 'Metal4 ' not in line: continue
            m=re.search(r'Metal4 (\d+) \+ SHAPE STRIPE \( (\d+) (\d+) \) \( (\d+) (\d+) \)',line)
            require(m is not None,'Unsupported Metal4 shape '+line)
            width,x,y,x2,y2=map(int,m.groups())
            require(x==x2 and y2>y and width%2==0,'Unsupported stripe direction or width')
            region.insert(k.Box(x-width//2,y,x+width//2,y2))
        require(not region.is_empty(),'Missing '+name)
        result[name]=region.merged()
    require(len(result)==2 and (result['VPWR'] & result['VGND']).is_empty(),'Bad special nets')
    return result

def extract(layout,lef):
    # Consecutive shapes in this stack touch via a metal-to-cut overlap.
    # Use drawing geometry only. Do not merge supplies via text labels.
    graph=k.LayoutToNetlist('sram',layout.dbu)
    stack=[]
    for layer in (8,19,10,29,30,49,50):
        region=k.Region(layout.top_cell().begin_shapes_rec(layout.layer(layer,0)))
        require(not region.is_empty(),f'No geometry on {layer}/0')
        graph.register(region,f'L{layer}')
        graph.connect(region)
        if stack:
            graph.connect(stack[-1],region)
        stack.append(region)
    graph.extract_netlist()
    ids={}
    supply={}
    for pin in ('VDD!','VDDARRAY!','VSS!'):
        section=lef.split('PIN '+pin+'\n',1)[1].split('END '+pin,1)[0]
        ports=re.findall(r'LAYER Metal4\s*;\s*RECT ([.0-9 ]+)\s*;',section)
        nodes=[]
        for port in ports:
            box=k.Box(*(round(float(v)*1000) for v in port.split()))
            net=graph.probe_net(stack[-1],box.center())
            require(net is not None,f'No Metal4 at {pin} center {box}')
            nodes.append(net.cluster_id)
        require(len(set(nodes))==1, f'{pin} ports belong to different extracted nets')
        ids[pin]=nodes[0]
        supply[pin]=graph.shapes_of_net(net,stack[-1],True).merged()
    require(len(set(ids.values()))==3,'Shorted SRAM supply groups')
    return supply

def verify(def_file,root):
    contents=Path(def_file).read_text()
    require('UNITS DISTANCE MICRONS 1000 ;' in contents,'Expected nm coordinates in DEF')
    stripes=read_stripes(contents)
    macros=re.findall(r'- (\w+) (RM_IHPSG13_\w+) \+ FIXED \( (\d+) (\d+) \) (\w+) ;',contents)
    require({m[0] for m in macros}=={'imem0','imem1','imem2','imem3','trace_mem'},'Unexpected SRAM set')
    regions={}
    print('instance,supply,lef_ports,contacted_ports,connected_ports,metal_overlap_um2,unexpected_metal_um2')
    for name,cell,x,y,orientation in macros:
        lef=(root/'lef'/(cell+'.lef')).read_text()
        layout=k.Layout()
        layout.read(str(root/'gds'/(cell+'.gds')))
        require(layout.dbu==0.001 and orientation in ('N','FS'),'Expected 1 nm macro grid with N/FS orientation')
        if cell not in regions:
            regions[cell]=extract(layout,lef)
        w,h=[round(float(v)*1000) for v in re.search(r'SIZE ([.\d]+) BY ([.\d]+) ;',lef).groups()]
        transform=k.Trans(0,orientation=='FS',int(x),int(y)+(h if orientation=='FS' else 0))
        bbox=k.Region(transform*k.Box(0,0,w,h))
        metal=k.Region(layout.top_cell().begin_shapes_rec(layout.layer(50,0))).merged().transformed(transform)
        require(not metal.is_empty(),'Empty SRAM Metal4 layer')
        for net,pins in [('VPWR',('VDD!','VDDARRAY!')),('VGND',('VSS!',))]:
            contacts=(stripes[net] & bbox) & metal
            covered=k.Region()
            rows=[]
            for pin in pins:
                section=lef.split('PIN '+pin+'\n',1)[1].split('END '+pin,1)[0]
                ports=re.findall(r'LAYER Metal4\s*;\s*RECT ([.0-9 ]+)\s*;',section)
                require(len(ports)==section.count('PORT') and len(ports)>0,'Unrecognized port on '+name+' '+pin)
                conductor=regions[cell][pin].transformed(transform)
                matches=0
                area=0
                for port in ports:
                    box=k.Box(*(round(float(v)*1000) for v in port.split()))
                    region=k.Region(transform*box)
                    cross=contacts & region
                    require((cross-conductor).is_empty(),f'{name} {pin} reaches the wrong metal net')
                    area+=cross.area()
                    matches+=int(not cross.is_empty())
                    covered+=region
                require(matches>=1,f'{name} {pin} has no physical stripe contact')
                rows.append((pin,len(ports),matches,area))
            extra=(contacts-covered).area()
            for pin,count,matches,area in rows:
                print(f'{name},{pin},{count},{matches},{count},{area/1e6:.3f},{extra/1e6:.3f}')
            require(extra==0,f'{net} meets Metal4 outside the expected SRAM supply terminals of {name}')

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('def_file',type=Path)
    args=parser.parse_args()
    verify(args.def_file,Path(os.environ['PDK_ROOT'])/'ihp-sg13cmos5l/libs.ref/sg13cmos5l_sram')
