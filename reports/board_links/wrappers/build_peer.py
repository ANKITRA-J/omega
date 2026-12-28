"""Build omega_arty_usb_peer or omega_arty_arp_peer at 36 MHz (900 MHz VCO / 25)."""
import hashlib, json, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PKGS = Path.home() / ".apio/packages"
PART = "xc7a35tcsg324-1"
SRC = ["fpga/arty_clock.v", "fpga/sram.v", "src/codec.v", "src/guard.v",
       "src/engine.v", "src/fabric.v", "src/host.v", "src/project.v"]

def run(cmd, log, output=None, cwd=None):
    with log.open("w") as f:
        if output:
            with output.open("wb") as out:
                subprocess.run(cmd, stdout=out, stderr=f, check=True, cwd=cwd)
        else:
            subprocess.run(cmd, stdout=f, stderr=subprocess.STDOUT, check=True, cwd=cwd)

def build(name):
    top = f"omega_arty_{name}_peer"
    vfile = HERE / f"arty_{name}_peer.v"
    out = ROOT / "build" / f"arty_{name}_peer"
    out.mkdir(parents=True, exist_ok=True)
    yosys = PKGS / "oss-cad-suite/bin/yosys"
    tools = PKGS / "openxc7/bin"
    db = tools.parent / "share/nextpnr/external/prjxray-db/artix7"
    part = db / PART / "part.yaml"
    rel_v = vfile.relative_to(ROOT)
    files = [str(rel_v)] + list(SRC)
    script = f"read_verilog -Isrc {' '.join(files)}; synth_xilinx -arch xc7 -top {top}; check -assert; write_json {out}/hardware.json"
    run([yosys, "-ql", out / "synth.log", "-p", script], out / "messages.log", cwd=ROOT)
    run([tools / "nextpnr-xilinx", "--device", PART, "-o", f"xdc={HERE}/arty_peer.xdc",
         "-o", f"fasm={out}/hardware.fasm", "--json", out / "hardware.json",
         "--report", out / "hardware.pnr"], out / "route.log")
    log = (out / "route.log").read_text()
    reported_vco = 1e6 / round(1e6 / 900)
    assert f"VCO frequency {reported_vco:.1f} MHz" in log
    assert "Derived frequency constraint of 36.0 MHz for net clk" in log
    res = json.loads((out / "hardware.pnr").read_text())
    clocks = res["fmax"]
    assert next(iter(clocks.values()))["achieved"] >= 36.0
    run([tools / "fasm2frames", "--part", PART, "--db-root", db, out / "hardware.fasm"],
        out / "frames.log", output=out / "hardware.frames")
    bit = out / f"omega-arty-{name}-peer.bit"
    run([tools / "xc7frames2bit", "--part_file", part, "--part_name", PART,
         "--frm_file", out / "hardware.frames", "--output_file", bit], out / "pack.log")
    summary = dict(device=PART, top=top, input_MHz=100, vco_MHz=900, target_MHz=36,
                   fmax_MHz=clocks,
                   resources={k: v for k, v in res["utilization"].items() if v["used"]},
                   clock_warning=[x.strip() for x in log.splitlines() if "clock-tree:" in x],
                   sha256=hashlib.sha256(bit.read_bytes()).hexdigest())
    (out / "result.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(bit, summary["sha256"])

if __name__ == "__main__":
    for n in sys.argv[1:]:
        build(n)
