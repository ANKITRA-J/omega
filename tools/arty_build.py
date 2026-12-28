"""Build the 100 MHz Arty A7-35T variants locally with Apio's installed tools."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
PART='xc7a35tcsg324-1'
SRC=['fpga/sram.v','src/codec.v','src/guard.v','src/engine.v',
     'src/fabric.v','src/host.v','src/project.v']

def run(cmd, logfile, *, output=None):
    print(' '.join(map(str,cmd)),flush=True)
    with logfile.open('w') as log:
        if output:
            with output.open('wb') as stream:
                subprocess.run(cmd,stdout=stream,stderr=log,check=True)
        else:
            subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,check=True)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('variant',choices=['arty','arty_link','arty_bus','arty_can'])
    parser.add_argument('--packages',type=Path,default=Path.home()/'.apio/packages')
    a=parser.parse_args()
    os.chdir(ROOT)
    build=Path('build')/a.variant
    build.mkdir(exist_ok=True,parents=True)
    yosys=a.packages/'oss-cad-suite/bin/yosys'
    tools=a.packages/'openxc7/bin'
    db=tools.parent/'share/nextpnr/external/prjxray-db/artix7'
    part=db/PART/'part.yaml'
    if not part.is_file() or not yosys.is_file():
        sys.exit('Apio openxc7 and oss-cad-suite packages required. See docs/arty.md')
    sources=['fpga/'+a.variant+'.v','fpga/arty_clock.v']
    if a.variant=='arty':
        subprocess.run([sys.executable,'tools/selftest.py'],check=True)
        sources+=['fpga/ulx3s.v','fpga/selftest.v']
    # Create fresh intermediate files and only replace the previous image
    # after both the timing and bitstream stages succeed.
    top='omega_'+a.variant
    xdc='fpga/'+a.variant+'.xdc'
    script=('read_verilog -Isrc -Ibuild '+' '.join(sources+SRC)+
            f'; synth_xilinx -arch xc7 -top {top}; check -assert; write_json {build}/hardware.json')
    run([yosys,'-ql',build/'synth.log','-p',script],build/'messages.log')
    route=build/'route.log'
    run([tools/'nextpnr-xilinx','--device',PART,'-o','xdc='+xdc,
         '-o',f'fasm={build}/hardware.fasm','--json',build/'hardware.json',
         '--report',build/'hardware.pnr'],route)
    package(build,tools,db,part,top)

def package(build,tools,db,part,top):
    route=build/'route.log'
    log=route.read_text()
    vco, mhz = (900, 36) if top in ('omega_arty_bus', 'omega_arty_can') else (1000, 25)
    # nextpnr quantizes periods to integer picoseconds (900 MHz -> 1111 ps).
    reported_vco = 1e6 / round(1e6 / vco)
    if not all(x in log for x in ('constrained to 100.0 MHz',f'VCO frequency {reported_vco:.1f} MHz',
                                  f'Derived frequency constraint of {mhz}.0 MHz for net clk')):
        sys.exit('Missing expected input, VCO or fabric clock constraint in '+str(route))
    result=json.loads((build/'hardware.pnr').read_text())
    clocks=result['fmax']
    def clock_ok(clock):
        return (abs(1e6 / clock['constraint'] - 1e6 / mhz) < 1 and
                clock['achieved'] >= max(mhz, clock['constraint']))
    if len(clocks)!=1 or not all(map(clock_ok, clocks.values())):
        sys.exit('Check reported clocks and margins in '+str(route))
    pulls = {'omega_arty_link': (3, 1), 'omega_arty_bus': (3, 2), 'omega_arty_can': (2, 6)}
    if top in pulls:
        down, up = pulls[top]
        fasm=(build/'hardware.fasm').read_text()
        if fasm.count('.PULLTYPE.PULLDOWN') < down or fasm.count('.PULLTYPE.PULLUP') < up:
            sys.exit('Missing input pulls in the Arty FASM')
    run([tools/'fasm2frames','--part',PART,'--db-root',db,build/'hardware.fasm'],
        build/'frames.log',output=build/'hardware.frames')
    tmp=build/'pending.bit'
    run([tools/'xc7frames2bit','--part_file',part,'--part_name',PART,'--frm_file',
         build/'hardware.frames','--output_file',tmp],build/'pack.log')
    if tmp.stat().st_size<1000000:
        sys.exit('Unexpectedly small bitstream')
    dest=build/('omega-'+build.name.replace('_','-')+'.bit')
    tmp.replace(dest)
    summary={'device':PART,'top':top,'input_MHz':100,'vco_MHz':vco,'fmax_MHz':clocks,
             'resources':{k:v for k,v in result['utilization'].items() if v['used']},
             'clock_warning':[x.strip() for x in log.splitlines() if 'clock-tree:' in x],
             'sha256':hashlib.sha256(dest.read_bytes()).hexdigest()}
    (build/'result.json').write_text(json.dumps(summary,indent=2)+'\n')
    print(dest,clocks)

if __name__=='__main__':
    main()
