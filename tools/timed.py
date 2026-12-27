"""Replay the two Omega bursts at 16.666 ns using one OpenSTA SDF corner."""
import argparse
from pathlib import Path
import os
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
TOP = 'tt_um_ankitraj_interval'
BUS = ('uo_out', 'uio_out', 'uio_oe')


def require(ok, why):
    if not ok:
        raise ValueError(why)


def delays(spec):
    # Nominal value within this library/RC corner, matching -Ttyp.
    vals = [float(v.split(':')[1]) for v in re.findall(r'\(([-.:\d]+)\)', spec)]
    require(1 <= len(vals) <= 2 and min(vals) >= 0, 'Bad delay '+spec)
    return vals[0], vals[-1]


def split_sdf(sdf):
    require('(TIMESCALE 1ns)' in sdf and '(DESIGN "'+TOP+'")' in sdf, 'Wrong SDF')
    units = sdf.split('\n (CELL\n')
    header = re.sub(r'\((VOLTAGE|TEMPERATURE) ([-\d.]+)::\2\)', r'(\1 \2:\2:\2)', units[0])
    cells, wires, ram = [], {}, {}
    for block in units[1:]:
        name = re.search(r'\(INSTANCE\s*(\w*)\)', block)[1]
        if not name:
            for src, dst, spec in re.findall(r'\(INTERCONNECT (\S+) (\S+) (.+)\)', block):
                require(dst not in wires, 'Multiple drivers on '+dst)
                wires[dst] = delays(spec)
        elif '(CELLTYPE "RM_' in block:
            for bit, spec in re.findall(r'\(IOPATH A_CLK A_DOUT\[(\d+)\] (.+)\)', block):
                ram[f'{name}.A_DOUT[{bit}]'] = delays(spec)
        else:
            # Icarus has no setup/hold checking. These remain in the STA reports.
            block = block.split('\n  (TIMINGCHECK')[0].split('\n )')[0]
            cells.append('\n (CELL\n'+block+'\n )')
    require(len(wires) == sdf.count('(INTERCONNECT ') > 0, 'Unparsed interconnect')
    require(len(ram) == 96, 'Missing SRAM outputs')
    cell_sdf = header+''.join(cells)+'\n)\n'
    require(cell_sdf.count('(IOPATH ')+len(ram) == sdf.count('(IOPATH '), 'Unparsed cell arcs')
    print(f'{len(wires)} interconnect delays, {len(ram)} SRAM delays, '
          f'{cell_sdf.count("(IOPATH ")} standard cell paths', flush=True)
    return cell_sdf, wires, ram


def instrument(netlist, wires, ram):
    # Insert each wire delay at its sink. Icarus cannot annotate bit-select
    # IOPATHs on A_DOUT, so insert a separate driver delay for each bit too.
    declarations = [' wire [7:0] internal_'+bus+';' for bus in BUS]
    def delayed(value, timing, output=False):
        if timing == (0, 0):
            return value
        a, b = timing
        node = 'omega_delay_'+str(len(declarations))
        dest, src = (value, node) if output else (node, value)
        declarations.append(f' wire {node}; assign #({a:.3f},{b:.3f}) {dest} = {src} ;')
        return node

    def instance(match):
        cell, name, args = match.groups()
        def port(m):
            pin, expr = m.groups()
            key = name+'.'+pin
            if expr.strip().startswith('{'):
                terms = expr.strip()[1:-1].split(',')
                for i, val in enumerate(reversed(terms)):
                    bit = f'{key}[{i}]'
                    if bit in wires:
                        terms[-1-i] = delayed(val, wires.pop(bit))
                    elif bit in ram:
                        terms[-1-i] = delayed(val, ram.pop(bit), output=True)
                expr = '{'+','.join(terms)+'}'
            elif key in wires:
                expr = delayed(expr, wires.pop(key))
            return f'.{pin}({expr})'
        return f' {cell} {name} ('+re.sub(r'\.(\w+)\(([^()]*)\)', port, args)+');'

    header, body = netlist.split(';', 1)
    # Preserve feedback on the internal net before the delay to the TT pin.
    for bus in BUS:
        body = re.sub(r'(?<![.\\\w])'+bus+r'(?=\[)', 'internal_'+bus, body)
    body = re.sub(r'^ +((?:sg13cmos5l_|RM_)\w+) (\w+) \((.*?)\);', instance, body, flags=re.M|re.S)
    for bus in BUS:
        for i in range(8):
            sig = f'{bus}[{i}]'
            src = delayed('internal_'+sig, wires.pop(sig))
            declarations.append(f' assign {sig} = {src};')
    require(not ram, f'Unused SRAM delays {list(ram)[:3]}')
    require(not wires, f'Unmapped sinks {list(wires)[:3]}')
    # Keep net declarations ahead of all the generated continuous assignments.
    pos = re.search(r'^ +(?:sg13cmos5l_|RM_)', body, re.M).start()
    return '`timescale 1ns/1ps\n'+header+';'+body[:pos]+'\n'.join(declarations)+'\n'+body[pos:]


def replay(path, nl, out):
    out.mkdir(parents=True, exist_ok=True)
    cell_sdf, wires, ram = split_sdf(path.read_text())
    (out/'cells.sdf').write_text(cell_sdf)
    (out/'timed.v').write_text(instrument(nl.read_text(), wires, ram))
    fixture = (ROOT/'fpga/selftest.v').read_text()
    # OpenROAD writes a different port order from the RTL.
    original = 'core(host,out,pads,drive,enables,1\'b1,clk,rst_n)'
    require(original in fixture, 'Update fixture port mapping')
    (out/'fixture.v').write_text(fixture.replace(original,
        "core(.ui_in(host),.uo_out(out),.uio_in(pads),.uio_out(drive),"
        ".uio_oe(enables),.ena(1'b1),.clk(clk),.rst_n(rst_n))"))
    lib = Path(os.environ['PDK_ROOT'])/'ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/verilog'
    cmd = ['iverilog','-g2012','-gspecify','-Ttyp','-DFUNCTIONAL','-DSIM',
           '-I'+str(ROOT/'build'),'-s','timed_tb','-o','demo.vvp',
           *sorted((ROOT/'test/sram_model').glob('*.v')), lib/'sg13cmos5l_udp.v',
           lib/'sg13cmos5l_stdcell.v','timed.v','fixture.v',ROOT/'verification/timed_tb.v']
    with (out/'compile.log').open('w') as f:
        subprocess.run(cmd, cwd=out, stdout=f, stderr=subprocess.STDOUT, check=True)
    with (out/'replay.log').open('w') as f:
        result = subprocess.run(['vvp','-N','demo.vvp'], cwd=out, stdout=f, stderr=subprocess.STDOUT)
    log = (out/'replay.log').read_text()
    print(log[-500:])
    require(result.returncode == 0 and 'Timed bursts passed' in log and
            not re.search('error|warning|fatal',log,re.I), 'Check '+str(out/'replay.log'))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('netlist', type=Path)
    p.add_argument('sdf', type=Path)
    p.add_argument('--output', type=Path, help='New per-corner replay directory')
    a = p.parse_args()
    if a.output:
        a.output = a.output.resolve()
        a.output.mkdir(parents=True, exist_ok=False)
    subprocess.run([sys.executable, ROOT/'tools/selftest.py'], check=True)
    replay(a.sdf, a.netlist, a.output or ROOT/'build/timing'/a.sdf.stem)
