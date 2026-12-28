"""Use a stable layout image resource name in the pinned paper renderer."""
import argparse
import os
from pathlib import Path
from tempfile import TemporaryDirectory

import build


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compare", action="store_true", help="rebuild without replacing Omega.pdf")
    args = parser.parse_args()
    # ReportLab hashes the image filename into the PDF object name. Give it
    # reports/final-layout.png on every machine, regardless of checkout path.
    os.chdir(build.ROOT)
    build.ROOT = Path(".")
    target = build.OUT
    with TemporaryDirectory() as tmp:
        build.OUT = Path(tmp) / target.name
        build.main()
        result = build.OUT.read_bytes()
        if args.compare:
            if target.read_bytes() != result:
                raise ValueError("PDF changed during rebuild")
        else:
            target.write_bytes(result)


if __name__ == "__main__":
    main()
