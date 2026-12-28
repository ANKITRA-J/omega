"""Force false acceptance inside disposable copies and test the outer checks.

Run with Python 3.11, KLayout 0.30.14 and the bench's built omega.so.
A normal test must pass. The same test against an always-accepting function
must fail on its known negative control. Other exceptions are infrastructure
errors, never detections. No source digest check is used as a detector.
"""
import ast
from dataclasses import dataclass
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
BENCH = ("verification/bench/pins.py", "tools/omega.py", "spec/interval.yaml",
         "build/competition/omega.so")
PROBE = "verification/meta_probes.py"


@dataclass(frozen=True)
class Gate:
    path: str
    function: str
    stub: str
    command: tuple
    dependencies: tuple
    control: str
    diagnostic: str = "AssertionError: bad input accepted"


GATES = (
    Gate("verification/bench/challenge.py", "vector", "return 'pass'",
         ("verification/bench/challenge.py", "--practice"), BENCH + ("verification/practice",),
         "incorrect response timing", "assert not score(dict(spec,programs=changed),vectors)['passed']"),
    Gate("tools/arty_link.py", "validate", "return None",
         ("verification/bench/host_check.py",),
         ("tools/omega.py", "tools/demo.py", "tools/endurance.py", "spec/interval.yaml", "firmware"),
         "missing flip19 inversion", "AssertionError: RuntimeError not raised"),
    Gate("verification/board_audit.py", "check_burst", "return value(row['status']) != REJECT",
         (PROBE, "board"), ("reports/board",), "corrupt source CRC with valid status"),
    Gate("verification/blind30/spec_audit.py", "violations", "return ()",
         ("verification/blind30/spec_audit.py",),
         BENCH + ("verification/blind30/exam.py", "verification/blind30/contracts.py",
                  "reports/blind30/public", "reports/blind30/private", "reports/blind30/attempt1",
                  "reports/blind30/spec_audit"),
         "surviving b01 threshold edit", "AssertionError: ('survived', 1,"),
    Gate("tools/boundary_lvs.py", "compare", "return True", (PROBE, "boundary"),
         ("tools/direct_lvs.py",), "swapped SRAM address pins", "ValueError: bad input accepted"),
    Gate("tools/check_metal.py", "check", "return None", (PROBE, "metal"), (),
         "Metal1 bridge between VPWR and VGND"),
    Gate("verification/priority3/results.py", "summary", "print('total 2873 2725 0 148 0 0 0')",
         (PROBE, "priority"), ("verification/priority3/recheck.py",
                               "reports/competition/mutants-timers.csv", "reports/competition/priority3"),
         "failed equivalence certificate"),
    Gate("tools/extracted.py", "require_clean", "return None", (PROBE, "timing"),
         ("tools/physical.py", "reports/final-checks.json"), "negative fast hold slack"),
)


def replace_body(path, gate):
    text = path.read_text()
    function, = [n for n in ast.parse(text).body
                 if isinstance(n, ast.FunctionDef) and n.name == gate.function]
    lines = text.splitlines(keepends=True)
    lines[function.body[0].lineno - 1:function.end_lineno] = ["    " + gate.stub + "\n"]
    path.write_text("".join(lines))


def exercise(gate, stub):
    with tempfile.TemporaryDirectory(prefix="omega-meta-") as name:
        tmp = Path(name)
        (tmp / ".meta-sandbox").touch()
        for item in dict.fromkeys((gate.path, gate.command[0], *gate.dependencies)):
            source, dest = ROOT / item, tmp / item
            dest.parent.mkdir(parents=True, exist_ok=True)
            if source.is_dir():
                shutil.copytree(source, dest, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
            else:
                shutil.copyfile(source, dest)
        if stub:
            replace_body(tmp / gate.path, gate)
        return subprocess.run([sys.executable, "-E", "-s", "-B", *gate.command],
                              cwd=tmp, text=True, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, timeout=90)


def main():
    import klayout.db as k
    print("Omega checker audit | isolated copies | KLayout", k.__version__)
    print("Each unmodified control must pass before its forced-acceptance trial.")
    print("Boundary, metal and timing use small fixtures. No chip sign-off or hardware rerun.")
    print("The board CRC stub preserves the status classification and accepts any CRC.")
    detected = escaped = errors = 0
    for gate in GATES:
        label = f"{gate.path}::{gate.function} | {gate.control}"
        try:
            normal = exercise(gate, False)
            if normal.returncode:
                raise RuntimeError("baseline failed\n" + normal.stdout)
            altered = exercise(gate, True)
            if altered.returncode == 0:
                print("ESCAPED |", label)
                escaped += 1
            elif altered.returncode == 1 and gate.diagnostic in altered.stdout:
                print("DETECTED |", label)
                detected += 1
            else:
                raise RuntimeError("unexpected failure\n" + altered.stdout)
        except (OSError, RuntimeError, ValueError, subprocess.TimeoutExpired) as exc:
            print("ERROR |", label, exc)
            errors += 1
    print(f"{len(GATES)} probes | {detected} detected | {escaped} escaped | {errors} errors")
    return int(bool(escaped or errors))


if __name__ == "__main__":
    sys.exit(main())
