"""Check the logic and wiring outside the two SRAM masters in a KLayout LVS database."""
import argparse
from collections import Counter
from pathlib import Path

import klayout.db as k
from direct_lvs import RAM, TOP

TOP_NAME = TOP.upper()
MASTERS = {name.upper(): n for name, n in zip(RAM, (109, 191))}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def key(name):
    return name.upper().replace('<', '[').replace('>', ']')


def index(items):
    objects = {}
    for obj in items:
        name = key(obj.name)
        require(name and name not in objects, 'Missing or ambiguous name '+name)
        objects[name] = obj
    return objects


def pins(cell, count):
    names = [key(p.name()) for p in cell.each_pin()]
    require(len(set(names)) == len(names) == count and all(names),
            'Missing, duplicate or unexpected pins on '+cell.name)
    return dict(zip(names, cell.each_pin()))


def boundary(netlist):
    # Capture roots before abstraction. Remove only newly orphaned SRAM internals.
    roots = list(netlist.top_circuits())
    require(len(roots) == 1 and key(roots[0].name) == TOP_NAME, 'Unexpected top cell')
    circuits = index(netlist.each_circuit())
    counts = Counter(key(s.circuit_ref().name) for s in roots[0].each_subcircuit())
    require([counts[name] for name in MASTERS] == [4, 1], 'Missing SRAM instances')
    for name, n in MASTERS.items():
        cell = circuits[name]
        for label, pin in pins(cell, n).items():
            cell.rename_pin(pin.id(), label)
        cell.blank()
    for cell in list(netlist.top_circuits()):
        if key(cell.name) != TOP_NAME:
            netlist.purge_circuit(cell)
    return index(netlist.each_circuit())


def compare(layout, source, a, b):
    # SPICE folds identifiers to uppercase. Match only names equal after case
    # folding and bus-delimiter normalization. Retain all standard-cell devices.
    require(a.keys() == b.keys(), 'Different sets of circuits')
    cmp = k.NetlistComparer()
    for name, cell in a.items():
        cmp.same_circuits(cell, b[name])
    models = index(layout.each_device_class())
    for name, model in index(source.each_device_class()).items():
        if name in models:
            cmp.same_device_classes(models[name], model)
    for name, count in {**MASTERS, TOP_NAME: 45}.items():
        left, right = pins(a[name], count), pins(b[name], count)
        require(left.keys() == right.keys(), 'Port names differ on '+name)
        if name == TOP_NAME:
            for label, pin in left.items():
                cmp.same_nets(a[name].net_for_pin(pin), b[name].net_for_pin(right[label]), True)
    ref = k.NetlistCrossReference()
    if not cmp.compare(layout, source, ref):
        return False
    # Reject ambiguous comparisons and permutations at the macro boundary.
    pairs = list(ref.each_circuit_pair())
    if len(pairs) != len(a) or any(p.status() != ref.Match for p in pairs):
        return False
    for name, count in {**MASTERS, TOP_NAME: 45}.items():
        pairs = list(ref.each_pin_pair(a[name]))
        if len(pairs) != count or any(p.status() != ref.Match or
                key(p.first().name()) != key(p.second().name()) for p in pairs):
            return False
    for category, iterator in [('nets', ref.each_net_pair), ('instances', ref.each_subcircuit_pair)]:
        counts = Counter(str(p.status()) for p in iterator(a[TOP_NAME]))
        if set(counts) != {'Match'}:
            return False
        print('Matched top-level', category, counts['Match'], flush=True)
    return True


def swap_address(top):
    # Negative control, applied to the in-memory reference only.
    cell = next(s for s in top.each_subcircuit() if key(s.circuit_ref().name) == RAM[0].upper())
    ports = pins(cell.circuit_ref(), 109)
    p, q = ports['A_ADDR[0]'], ports['A_ADDR[1]']
    x, y = cell.net_for_pin(p.id()), cell.net_for_pin(q.id())
    require(x and y and x != y, 'Address nets missing or tied together')
    cell.disconnect_pin(p)
    cell.disconnect_pin(q)
    cell.connect_pin(p, y)
    cell.connect_pin(q, x)
    print('Swapped two address wires on', cell.name, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('database', type=Path, help='LVS database from the strict comparison')
    parser.add_argument('--negative-control', action='store_true', help='Also test a swapped address pair')
    args = parser.parse_args()
    db = k.LayoutVsSchematic()
    db.read(str(args.database))
    layout, source = db.netlist(), db.reference
    a, b = boundary(layout), boundary(source)
    require(compare(layout, source, a, b), 'SRAM boundary comparison failed')
    print('Matched', len(a), 'circuits with SRAM interiors excluded. Full LVS is separate.', flush=True)
    if args.negative_control:
        swap_address(b[TOP_NAME])
        require(not compare(layout, source, a, b), 'Missed SRAM pin swap')
        print('Negative control detected')


if __name__ == '__main__':
    main()
