"""Paired controls for the checker audit. Run inside the disposable tree only."""
import contextlib
import io
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / path) for path in ("tools", "verification/priority3")]


def rejected(call, kind, message):
    try:
        call()
    except kind as error:
        if message not in str(error):
            raise
        return
    raise AssertionError("bad input accepted")


def priority():
    import results
    folder = results.PUBLISHED
    with contextlib.redirect_stdout(io.StringIO()):
        results.summary(folder)
        proof = folder / "equivalence.csv"
        proof.write_text(proof.read_text().replace(",PASS", ",FAIL", 1))
        rejected(lambda: results.summary(folder), ValueError, "Failed or duplicate proof")


def board():
    import board_audit
    board_audit.bursts()
    path = board_audit.BOARD / "pi3-bitbang-1g.jsonl"
    rows = list(map(json.loads, path.read_text().splitlines()))
    rows[1]["source_crc"] ^= 1
    path.write_text("".join(json.dumps(row) + "\n" for row in rows))
    rejected(board_audit.bursts, ValueError, "CRC mismatch")


def boundary():
    import boundary_lvs as lvs
    import klayout.db as k

    def netlist():
        net = k.Netlist()

        def cell(name):
            c = k.Circuit()
            c.name = name
            net.add(c)
            return c

        top = cell(lvs.TOP_NAME)
        wires = []
        for i in range(45):
            label = f"T{i}"
            wire = top.create_net(label)
            top.connect_pin(top.create_pin(label), wire)
            wires.append(wire)
        for name, count in lvs.MASTERS.items():
            ram = cell(name)
            for i in range(count):
                ram.create_pin(f"A_ADDR[{i}]")
            for j in range(4 if count == 109 else 1):
                inst = top.create_subcircuit(ram, f"X{count}_{j}")
                for i in range(count):
                    inst.connect_pin(i, wires[(i + j) % 45])
        return net, lvs.boundary(net)

    layout, a = netlist()
    source, b = netlist()
    lvs.require(lvs.compare(layout, source, a, b), "good boundary rejected")
    lvs.swap_address(b[lvs.TOP_NAME])
    lvs.require(not lvs.compare(layout, source, a, b), "bad input accepted")


def metal():
    import check_metal
    import klayout.db as k

    # Two vertical via stacks. A Metal1 bridge shorts the two supply nets.
    os.environ["PDK_ROOT"] = str(Path.cwd())
    lef = Path("ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/lef/sg13cmos5l_stdcell.lef")
    lef.parent.mkdir(parents=True)
    lef.write_text("")  # DEF top pins only, no standard cells
    layout = k.Layout()
    layout.dbu = 0.001
    top = layout.create_cell("FIXTURE")
    pins = []
    for supply, x in [("VPWR", 500), ("VGND", 2500)]:
        for n in (8, 19, 10, 29, 30, 49, 50):
            top.shapes(layout.layer(n, 0)).insert(k.Box(x-100, 400, x+100, 600))
        pins.append(f"- {supply} + LAYER Metal1 ( -50 -50 ) ( 50 50 ) "
                    f"+ LAYER Metal4 ( -50 -50 ) ( 50 50 ) + FIXED ( {x} 500 ) N ;")
    text = "\n".join(["DESIGN FIXTURE ;", "UNITS DISTANCE MICRONS 1000 ;",
                      "SPECIALNETS 2 ;", "- VPWR ( * VPWR ) ;", "- VGND ( * VGND ) ;",
                      "END SPECIALNETS", "COMPONENTS 0 ;", "END COMPONENTS",
                      "PINS 2 ;", *pins, "END PINS", "NETS 0 ;", "END NETS", ""])
    gds = Path("fixture.gds")
    layout.write(str(gds))
    check_metal.check(gds, text, False)
    top.shapes(layout.layer(8, 0)).insert(k.Box(500, 450, 2500, 550))
    layout.write(str(gds))
    with contextlib.redirect_stdout(io.StringIO()) as out:
        rejected(lambda: check_metal.check(gds, text, False), SystemExit, "1")
    if "shared clusters 1" not in out.getvalue():
        raise ValueError("did not exercise the short-circuit path")


def timing():
    import extracted
    # Small synthetic LibreLane state chain. Use real archived timing rows
    # for the good case. No routing, extraction or STA is performed here.
    run = Path.cwd()
    steps = ("detailedrouting", "repairantennaspostdrt", "checkantennas",
             "fillinsertion", "rcx", "stapostpnr")
    route, repair, antenna, fill, rcx, sta = folders = [
        run / f"{i:02}-openroad-{s}" for i, s in enumerate(steps)]
    for folder in folders:
        folder.mkdir()

    def view(folder, key):
        p = folder / ("fixture." + key)
        p.write_text("fixture")
        return str(p)

    def write(folder, state, which="out"):
        (folder / f"state_{which}.json").write_text(json.dumps(state))

    origin = {"odb": view(route, "odb")}
    repaired = {"odb": view(repair, "odb")}
    write(route, origin)
    write(repair, origin, "in")
    write(repair, repaired)
    write(antenna, repaired, "in")
    write(fill, repaired, "in")
    (antenna / "or_metrics_out.json").write_text(json.dumps({
        "antenna__violating__nets": 0, "antenna__violating__pins": 0}))
    filled = {key: view(fill, key) for key in ("odb", "nl", "pnl", "def")}
    write(fill, filled)
    write(rcx, filled, "in")
    filled["spef"] = {"nom": view(rcx, "spef")}
    write(rcx, filled)
    write(sta, filled, "in")
    metrics = {"design__instance__count__class:fill_cell": 1, "route__drc_errors": 0}
    for corner in extracted.CORNERS:
        (sta / corner).mkdir()
        (sta / corner / "unpropagated.rpt").touch()
        metrics["timing__unannotated_net_filtered__count__corner:" + corner] = 0
    write(sta, dict(filled, metrics=metrics))
    rows = json.loads((ROOT / "reports/final-checks.json").read_bytes())["extracted"]
    extracted.require_clean(run, rows)
    rows[-1][4] = -0.001
    rejected(lambda: extracted.require_clean(run, rows), ValueError,
             "Clock, timing, or electrical requirements failed")


if __name__ == "__main__":
    if ROOT != Path.cwd() or not (ROOT / ".meta-sandbox").is_file():
        sys.exit("Run verification/meta_check.py instead")
    {"priority": priority, "board": board, "boundary": boundary,
     "metal": metal, "timing": timing}[sys.argv[1]]()
