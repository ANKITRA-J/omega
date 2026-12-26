"""Repository and PDK paths may contain spaces. Use the cocotb Python runner."""
import argparse
import os
from pathlib import Path
import sys
import tempfile
from xml.etree import ElementTree as ET
from cocotb_tools.runner import get_runner

ROOT=Path(__file__).resolve().parents[1]

def run(test_filter=None, gates=None, sim='icarus', waves=False, fpga=False, global_gates=None):
    test=ROOT/'test'
    src=ROOT/'src'
    label='global-gate' if global_gates else 'gate' if gates else 'fpga' if fpga else sim
    sweep=test_filter=='burst' and not (gates or global_gates or fpga) and os.getenv('OMEGA_SWEEP')=='1'
    if sweep:
        label='sweep'
    gates=global_gates or gates
    out=ROOT/'build'/label
    out.mkdir(exist_ok=True,parents=True)
    models=sorted((test/'sram_model').glob('*.v'))
    if fpga:
        models=[ROOT/'fpga/sram.v']
    if gates:
        lib=Path(os.environ['PDK_ROOT'])/'ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/verilog'
        sources=sorted(lib.glob('sg13cmos5l_udp.v'))+[lib/'sg13cmos5l_stdcell.v',Path(gates).resolve()]
    else:
        sources=sorted(src.glob('*.v'))
    sys.path.insert(0,str(test))
    runner=get_runner(sim)
    with tempfile.TemporaryDirectory(prefix='om-test-',dir='/tmp') as tmp:
        work=Path(tmp)
        runner.build(sources=models+sources+[test/'tb.v'],includes=[src],
                     defines={'SIM':1,'FUNCTIONAL':1,'CAPTURE':1,**({'DUMP':1} if waves else {})},hdl_toplevel='tb',build_dir=work/'obj',
                     build_args=['-Wno-fatal','--timing','--assert','-CFLAGS','-std=c++20','-j','3'] if sim=='verilator' else [],
                     waves=waves)
        runner.test(hdl_toplevel='tb',test_module='test',test_dir=work,
                    test_filter=test_filter,log_file=out/'simulation.log',waves=waves,
                    extra_env={'OMEGA_OUT':str(out),'OMEGA_SWEEP':'1' if sweep else '0'})
        (out/'ports.csv').write_bytes((work/'ports.csv').read_bytes())
        xml=(work/'results.xml').read_bytes()
        (out/'results.xml').write_bytes(xml)
        if waves and (work/'tb.fst').exists():
            (out/'tb.fst').write_bytes((work/'tb.fst').read_bytes())
        cases=[t for t in ET.fromstring(xml).iter('testcase') if t.find('skipped') is None]
        failed=[t.get('name') for t in cases if t.find('failure') is not None or t.find('error') is not None]
        print(f'{label} {len(cases)-len(failed)}/{len(cases)} passed. Failures {failed}')
        if failed or not cases or (not test_filter and len(cases)!=13):
            print((out/'simulation.log').read_text()[-2800:])
            raise SystemExit(1)

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--filter')
    inputs=ap.add_mutually_exclusive_group()
    inputs.add_argument('--gates')
    inputs.add_argument('--global-gates',help='Unpowered global-route netlist, separate output directory')
    inputs.add_argument('--fpga', action='store_true')
    ap.add_argument('--sim',default='icarus')
    ap.add_argument('--waves',action='store_true')
    a=ap.parse_args()
    run(a.filter,a.gates,a.sim,a.waves,a.fpga,a.global_gates)
