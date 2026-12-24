"""Stage in a path without spaces for Icarus, make, and cocotb."""
import argparse
import os
from pathlib import Path
import shutil
import sys
import tempfile
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / 'build'
MUTANTS = [
    ('baud', 'programs/uart.asm', '@433', '@434', 'uart', 'TX bit'),
    ('od', 'src/engine.v', 'oe[pin] <= !arg[4] || !serial;', "oe[pin] <= 1'b1;",
     'i2c', 'I2C bus bits'),
    ('threshold', 'src/engine.v', 'elapsed >= span', 'elapsed > span',
     'latency', 'pulse width 32'),
]


def run(gates=None, mutation=None):
    label = mutation[0] if mutation else ('gl' if gates else 'rtl')
    out = BUILD / label
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='interval-', dir='/tmp') as scratch:
        project = Path(scratch)
        for folder in ('src', 'tools', 'programs', 'test'):
            shutil.copytree(ROOT / folder, project / folder, ignore=shutil.ignore_patterns(
                '__pycache__', 'output', 'results.xml', 'tb.fst', 'sim_build', 'gate_level_netlist.v'))
        tb = project / 'test'
        # The template Makefile remains the CI entry point. The Python runner
        # keeps local simulator arguments intact even when a venv has spaces.
        from cocotb_tools.runner import get_runner
        runner = get_runner("icarus")
        options = {}
        sources = sorted((project / "src").glob("*.v"))
        if gates:
            pdk = os.environ.get("PDK", "ihp-sg13cmos5l")
            lib = Path(os.environ["PDK_ROOT"]) / pdk / "libs.ref"
            cell = pdk.removeprefix("ihp-")
            prefix = lib / (cell + "_stdcell") / "verilog" / cell
            sources = [lib / (cell + "_io") / "verilog" / (cell + "_io.v")]
            sources += [Path(str(prefix) + suffix) for suffix in ("_udp.v", "_stdcell.v")
                        if Path(str(prefix) + suffix).exists()]
            sources.append(gates.resolve())
            options = dict(GL_TEST=1, FUNCTIONAL=1, SIM=1)
        selected = None
        if mutation:
            _, filename, old, new, test, diagnostic = mutation
            path = project / filename
            original = path.read_text()
            assert original.count(old) == 1
            path.write_text(original.replace(old, new))
            selected = r'^test\.' + test + '$'
        # tb.v supplies its own $dumpfile. Only ask vvp to select FST format.
        runner.build(sources=sources + [tb / 'tb.v'], hdl_toplevel="tb",
                     defines=options, build_dir=tb / 'sim_build')
        sys.path.insert(0, str(tb))
        try:
            runner.test(hdl_toplevel="tb", test_module="test", test_dir=tb,
                        test_filter=selected, waves=True, log_file=out / 'simulation.log')
        finally:
            sys.path.pop(0)
        log = (out / 'simulation.log').read_text()
        print(log if not mutation else '\n'.join(x.strip() for x in log.splitlines()
              if 'Traceback' in x or 'AssertionError' in x or 'TESTS=' in x))
        shutil.copyfile(tb / 'results.xml', out / 'results.xml')
        xml = ET.parse(tb / 'results.xml')
        ran = [x for x in xml.iter('testcase') if x.find('skipped') is None]
        failures = [x for x in ran if x.find('failure') is not None]
        if mutation:
            assert len(ran) == len(failures) == 1 and failures[0].get('name') == test
            assert diagnostic in log, f'Unexpected failure for {label}'
            print(f'Detected {label} mutation in {test}')
        else:
            assert len(ran) >= 9 and not failures and not list(xml.iter('error'))
            shutil.copyfile(tb / 'tb.fst', out / 'tb.fst')
            shutil.copytree(tb / 'output', out / 'output', dirs_exist_ok=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--gates', type=Path)
    group.add_argument('--mutate', action='store_true')
    args = parser.parse_args()
    if not __debug__:
        sys.exit('Run with assertions enabled')
    if args.mutate:
        for change in MUTANTS:
            run(mutation=change)
    else:
        run(args.gates)
