"""Rerun the original 81-program mutation pass without changing the earlier run."""
import csv
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
ARCHIVE = ROOT / "reports/competition/mutants-timers.csv"


def index(path):
    with path.open() as f:
        rows = list(csv.DictReader(f))
    records = {row["sha256"]: row for row in rows}
    if len(records) != 2002 or len(rows) != len(records):
        raise ValueError(f"Expected 2,002 unique engine variants in {path}")
    return records


def rerun(out):
    out.mkdir(parents=True, exist_ok=False)
    with TemporaryDirectory(prefix="omega-recheck-") as work:
        # The original runner writes build/competition/mutants.csv relative to its own file.
        tmp = Path(work)
        for name in ("tools", "src", "spec"):
            (tmp / name).symlink_to(ROOT / name, target_is_directory=True)
        for name in ("verification/bench/mutations.py", "verification/reference.py",
                     "verification/lane_tb.v"):
            (tmp / name).parent.mkdir(parents=True, exist_ok=True)
            (tmp / name).write_bytes((ROOT / name).read_bytes())
        cmd = [sys.executable, "-u", "verification/bench/mutations.py", "--count", "2002", "--timers"]
        subprocess.run(cmd, cwd=tmp, check=True)
        result = (tmp / "build/competition/mutants.csv").read_bytes()
        (out / "recheck.csv").write_bytes(result)
        if index(out / "recheck.csv") != index(ARCHIVE):
            raise ValueError("Recheck differs from archived results, inspect before continuing")
        print("PASS 2,002 rerun variants matched by SHA-256, outcome and first discrepancy cycle")


if __name__ == "__main__":
    rerun(Path(sys.argv[1]))
