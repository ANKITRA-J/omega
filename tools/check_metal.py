"""Compare Omega's DEF terminal connections to actual IHP metal in KLayout GDS."""
import argparse
from collections import Counter, defaultdict
import os
from pathlib import Path
import re

import klayout.db as k


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def records(text, section):
    body = re.search(rf'^{section} (\d+) ;\n(.*?)^END {section}', text, re.M | re.S)
    rows = re.findall(r'^\s*- (.*?) ;', body[2], re.M | re.S)
    require(len(rows) == int(body[1]), 'Incomplete ' + section)
    return rows


def read_lef(path):
    for name, body in re.findall(r'^MACRO +(\S+)(.*?)^END +\1\s*$', path.read_text(), re.S | re.M):
        width, height = map(float, re.search(r'SIZE +([\d.]+) BY ([\d.]+)', body).groups())
        pins = {}
        for pin, spec in re.findall(r'^  PIN +(\S+)(.*?)^  END +\1\s*$', body, re.S | re.M):
            pts = []
            for port in spec.split('PORT')[1:]:
                # One interior point per access port. Some cells describe a
                # non-rectangular pin with several overlapping rectangles.
                boxes = []
                for layer, shapes in re.findall(r'LAYER Metal(\d) *;(.*?)(?=LAYER|END|$)', port, re.S):
                    for rect in re.findall(r'RECT ([-.\d ]+) *;', shapes):
                        box = k.Box(*(round(float(v)*1000) for v in rect.split()))
                        boxes.append((int(layer), box))
                require(boxes, f'No metal for {name}.{pin}')
                layer, box = max(boxes, key=lambda pair: pair[1].area())
                pts.append((layer, box.center()))
            require(pts, f'No ports for {name}.{pin}')
            pins[pin] = pts
        yield name, (round(width*1000), round(height*1000), pins)


def terminals(text, root, power_only):
    cells = dict(read_lef(root/'sg13cmos5l_stdcell/lef/sg13cmos5l_stdcell.lef'))
    nets = defaultdict(list)
    inst = {}
    supplies = {}
    for row in records(text, 'SPECIALNETS'):
        name = row.split()[0]
        for pin in re.findall(r'\( \* (\S+) \)', row):
            supplies[pin] = name
    require(set(supplies.values()) == {'VPWR', 'VGND'}, 'Unexpected supplies')
    for row in records(text, 'COMPONENTS'):
        name, cell = row.split()[:2]
        if cell not in cells:
            cells.update(read_lef(root/'sg13cmos5l_sram/lef'/(cell+'.lef')))
        w, h, pins = cells[cell]
        x, y, orient = re.search(r'(?:PLACED|FIXED) \( (\d+) (\d+) \) (\w+)', row).groups()
        rot, mirror, dx, dy = {'N': (0,False,0,0), 'FS': (0,True,0,h),
                               'S': (2,False,w,h), 'FN': (2,True,w,0)}[orient]
        trans = k.Trans(rot, mirror, int(x)+dx, int(y)+dy)
        inst[name] = trans, pins
        for pin in pins.keys() & supplies.keys():
            for layer, pt in pins[pin]:
                nets[supplies[pin]].append((name+'.'+pin, layer, trans*pt))
    ports = {}
    for row in records(text, 'PINS'):
        name = row.split()[0]
        x, y = map(int, re.search(r'(?:PLACED|FIXED) \( (\d+) (\d+) \) N', row).groups())
        pts = []
        for layer, a,b,c,d in re.findall(r'LAYER Metal(\d) \( (-?\d+) (-?\d+) \) \( (-?\d+) (-?\d+) \)', row):
            pt = k.Box(*map(int, (a,b,c,d))).center()
            pts.append((int(layer), k.Point(pt.x+x, pt.y+y)))
        require(pts, 'No port for '+name)
        ports[name] = pts
        if name in ('VPWR','VGND'):
            nets[name].extend((name, layer, pt) for layer, pt in pts)
    if not power_only:
        for row in records(text, 'NETS'):
            spec = row.split(' +', 1)[0]
            name = spec.split()[0]
            links = re.findall(r'\( (\S+) (\S+) \)', spec)
            require(len(links) == spec.count('( '), 'Unparsed connections on '+name)
            for instance, pin in links:
                if instance == 'PIN':
                    pts = ports[pin]
                else:
                    trans, pins = inst[instance]
                    pts = [(ly, trans*pt) for ly, pt in pins[pin]]
                nets[name].extend((instance+'.'+pin, ly, pt) for ly, pt in pts)
    print(f'{len(inst)} instances, {len(ports)} external terminals')
    for name in ('VPWR', 'VGND'):
        cnt = Counter(layer for _,layer,_ in nets[name])
        require(cnt[1] and cnt[4], 'Missing power pins')
        print(f'{name} probe points by metal layer {dict(sorted(cnt.items()))}')
    return nets


def check(gds, text, power_only):
    root = Path(os.environ['PDK_ROOT'])/'ihp-sg13cmos5l/libs.ref'
    require('UNITS DISTANCE MICRONS 1000 ;' in text, 'Unexpected DEF units')
    nets = terminals(text, root, power_only)
    layout = k.Layout()
    layout.read(str(gds))
    top = layout.top_cell()
    require(layout.dbu == 0.001 and 'DESIGN '+top.name+' ;' in text, 'Check GDS units and design')
    graph = k.LayoutToNetlist(k.RecursiveShapeIterator(layout, top, []))
    # No labels, implicit global connections or LEF obstructions are used.
    stack = []
    for layer in (8, 19, 10, 29, 30, 49, 50):
        reg = graph.make_polygon_layer(layout.layer(layer, 0), f'L{layer}')
        require(not reg.is_empty(), f'No drawing geometry on {layer}/0')
        graph.connect(reg)
        if stack:
            graph.connect(stack[-1], reg)
        stack.append(reg)
    graph.extract_netlist()
    owners = {}
    errors = Counter()
    for name, points in nets.items():
        ids = set()
        for pin, layer, pt in points:
            net = graph.probe_net(stack[2*layer-2], pt)
            if not net or net.circuit().name != top.name:
                if errors['unresolved'] < 4:
                    print('Unresolved', name, pin, layer, pt)
                errors['unresolved'] += 1
                continue
            ids.add(net.cluster_id)
        if len(ids) > 1:
            if errors['opens'] < 4:
                print('Open', name, len(ids), 'clusters')
            errors['opens'] += 1
        for cluster in ids:
            other = owners.setdefault(cluster, name)
            if other != name:
                if errors['shorts'] < 4:
                    print('Short', name, other)
                errors['shorts'] += 1
    print(f'{len(nets)} DEF nets, {len(owners)} GDS clusters, {sum(map(len,nets.values()))} probe points')
    print('Unresolved points {unresolved}, split nets {opens}, shared clusters {shorts}'.format_map(errors))
    if errors or not nets:
        raise SystemExit(1)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('gds', type=Path)
    parser.add_argument('placed_def', type=Path)
    parser.add_argument('--power-only', action='store_true', help='Only probe VPWR and VGND')
    args = parser.parse_args()
    check(args.gds, args.placed_def.read_text(), args.power_only)
