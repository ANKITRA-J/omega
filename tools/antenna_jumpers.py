"""Seed two antenna jumps for a new detailed route of the reviewed DELAY 2 design.

The two nets have no spare receiver slots for diode pins. This changes
only wire geometry on a copy of the pre-antenna checkpoint. The short
Metal2 gap on the period net needs rerouting for via spacing. Always
run detailed routing, antenna repair, fill, extraction and checks afterwards.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re

import odb

SOURCE = '5d2b840cb8b23de0ad5cbc66d90ebd0f0f83d891350865226aea580098487891'
RESTART_ODB = 'd8f4121fcddbe99e23eae80274a80fd786e87bcde5d3aa6c2c1e369fc7291d6d'
RESTART_DEF = 'fa2521a070ee383a4041f476d4397d9a90c8f67546ebf0fe2504cb86bef6710b'

# Dimensions in database units (nm). Only the two reviewed straight spans
# change layer. Keep the original wire and via types elsewhere.
JUMPERS = {
    r'engines\[1\].cpu.period\[0\]': (
        'Metal2 ( 1130400 459060 ) ( * 490140 )',
        ('Metal2 ( 1130400 459060 ) ( * 464940 )',
         'Metal2 ( 1130400 464940 ) Via2_YX',
         'Metal3 ( 1130400 464940 ) ( * 465360 )',
         'Metal3 ( 1130400 464940 ) RECT ( -145 -100 145 520 )',
         'Metal2 ( 1130400 465360 ) Via2_YX',
         'Metal2 ( 1130400 465360 ) ( * 490140 )')),
    'uio_out[1]': (
        'Metal3 ( 170880 622860 ) ( 250560 * )',
        ('Metal3 ( 170880 622860 ) ( 211200 * )',
         'Metal3 ( 211200 622860 ) Via3_XY',
         'Metal4 ( 211200 622860 ) ( 212160 * )',
         'Metal3 ( 212160 622860 ) Via3_XY',
         'Metal3 ( 212160 622860 ) ( 250560 * )')),
}


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def encode(op, tech, path):
    """Translate the simple DEF path forms present on these two signals."""
    match = re.fullmatch(r'(Metal[1-4]) \( (\d+) (\d+) \) (.*)', path)
    if not match:
        raise ValueError('Unknown wire geometry '+path)
    layer, x, y, tail = match.groups()
    op.newPath(tech.findLayer(layer), 'ROUTED')
    op.addPoint(int(x), int(y))
    if tail.startswith('Via'):
        op.addTechVia(tech.findVia(tail))
    elif tail.startswith('RECT'):
        op.addRect(*map(int, tail.split()[2:-1]))
    else:
        end = re.fullmatch(r'\( (\*|\d+) (\*|\d+)(?: (\d+))? \)', tail)
        if not end:
            raise ValueError('Unknown endpoint '+tail)
        u, v, extension = end.groups()
        op.addPoint(int(x if u == '*' else u), int(y if v == '*' else v),
                    *([] if extension is None else [int(extension)]))


def recover(snapshot, out):
    if digest(snapshot) != SOURCE:
        raise ValueError('Different route. Analyze its antenna and DRC reports independently.')
    state = json.loads((snapshot.parent/'state_out.json').read_text())
    if Path(state['odb']).resolve() != snapshot or state['metrics']['route__drc_errors']:
        raise ValueError('Expected the completed zero-marker route')
    out.mkdir(parents=True, exist_ok=False)
    db = odb.dbDatabase.create()
    odb.read_db(db, str(snapshot))
    block = db.getChip().getBlock()
    original = out/'original.def'
    odb.write_def(block, str(original))
    text = original.read_text()
    for name, (old, new) in JUMPERS.items():
        body = text.split(' - '+name+' (', 1)[1].split(';', 1)[0]
        if body.count(old) != 1:
            raise ValueError('Unexpected geometry on '+name)
        op = odb.dbWireEncoder()
        op.begin(block.findNet(name).getWire())
        for path in re.split(r'\n +(?:\+ ROUTED|NEW) ', body)[1:]:
            for segment in new if path.strip() == old else [path.strip()]:
                encode(op, db.getTech(), segment)
        op.end()
    odb.write_db(db, str(out/'restart.odb'))
    odb.write_def(block, str(out/'restart.def'))
    # Covers every instance, terminal and wire in the exported design.
    if digest(out/'restart.def') != RESTART_DEF or digest(out/'restart.odb') != RESTART_ODB:
        raise ValueError('The regenerated geometry differs from the reviewed routing input')
    for key in ('def', 'odb'):
        state[key] = str(out/('restart.'+key))
    (out/'restart.json').write_text(json.dumps(state, indent=2)+'\n')
    print('Unverified route. Resume from OpenROAD.DetailedRouting with', out/'restart.json')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('snapshot', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    source = args.snapshot.resolve(strict=True)
    recover(source, args.output.resolve())
