"""Rebuild three annotated host SPI sweeps in scratch directories."""
import csv
import hashlib
import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "verification/bench"))
from replay import ARCHIVE, CORNERS, TOP, check, split_sdf, instrument

WORK = ROOT / "build/mux_sweep"
FIELDS = "corner,total_ps,ui_ps,uo_ps,samples,bit_errors,early_errors,setup_ps,hold_ps,pass".split(",")


def run(corner):
    work = WORK / corner
    work.mkdir(parents=True, exist_ok=True)
    sdf = ARCHIVE / "sdf" / corner / (TOP+"__"+corner+".sdf")
    check(sdf, corner)
    cells, wires, ram = split_sdf(sdf.read_text())
    (work/"cells.sdf").write_text(cells)
    (work/"timed.v").write_text(instrument((ARCHIVE/"nl"/(TOP+".nl.v")).read_text(), wires, ram))
    lib = Path(os.environ["PDK_ROOT"]).resolve()/"ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/verilog"
    models = [lib/"sg13cmos5l_udp.v", lib/"sg13cmos5l_stdcell.v", *sorted((ROOT/"test/sram_model").glob("*.v"))]
    cmd = ["iverilog", "-g2012", "-DFUNCTIONAL", "-DSIM", "-gspecify", "-Ttyp",
           "-s", "mux_tb", "-o", "run.vvp", *models, "timed.v", HERE/"mux_tb.v"]
    with (work/"compile.log").open("w") as f:
        subprocess.run(cmd, cwd=work, stdout=f, stderr=subprocess.STDOUT, check=True)
    with (work/"sim.log").open("w") as f:
        subprocess.run(["vvp","-N","run.vvp"], cwd=work, stdout=f, stderr=subprocess.STDOUT, check=True)
    log = (work/"sim.log").read_text()
    if re.search("warning|error|fatal", log, re.I):
        raise RuntimeError(corner+" annotation or simulation issue")
    rows = [[int(x) for x in line.split(",")[1:]] for line in log.splitlines() if line.startswith("ROW,")]
    lo, hi = map(int,re.search(r"BRACKET,(\d+),(\d+)",log).groups())
    points = {r[0]:r[-1] for r in rows}
    if (len(points)!=len(rows) or hi!=lo+1 or points[lo]!=1 or points[hi]!=0
            or not all(k in points for k in range(0,30001,1000))):
        raise RuntimeError("Incomplete sweep")
    for d,a,b,n,errors,early,setup,hold,passed in rows:
        if (a+b!=d or n!=96 or passed!=int(errors==early==0 and setup>2000 and hold>1000)
                or passed!=int(d<=lo)):
            raise RuntimeError("Check non-monotone or inconsistent samples")
    return corner,rows,lo,hi,models


def main():
    check(ARCHIVE/"nl"/(TOP+".nl.v"), "nl")
    check(ARCHIVE/"gds"/(TOP+".gds"), "gds")
    with ThreadPoolExecutor(3) as pool:
        results = list(pool.map(run,CORNERS))
    with (WORK/"sweep.csv").open("w",newline="") as f, (WORK/"sweep.log").open("w") as log:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(FIELDS)
        print(subprocess.check_output(["iverilog","-V"],text=True,stderr=subprocess.DEVNULL).splitlines()[0].strip(), file=log)
        print("Period 16666 ps, SCLK half-period 49998 ps, master aperture -2000/+1000 ps",file=log)
        gold = json.loads((ROOT/"reports/final-checks.json").read_text())["inputs_sha256"]
        for key in ("gds","nl",*CORNERS):
            print(key,gold[key],file=log)
        for path in results[0][4]:
            print(path.name,hashlib.sha256(path.read_bytes()).hexdigest(),file=log)
        for corner,rows,lo,hi,_ in results:
            writer.writerows([[corner,*r] for r in rows])
            print(corner,len(rows),"points, pass through",lo,"ps, first fail",hi,"ps",file=log)
            print(corner,lo,hi)
    from plot import plot
    plot(WORK)


if __name__=="__main__":
    main()
