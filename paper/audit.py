"""Offline manuscript cross-checks. Reads archives only. No simulator or board access."""
from collections import Counter
import csv
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys
from xml.etree import ElementTree

if not __debug__:
    sys.exit("Run without -O to enable the audit assertions")

ROOT = Path(__file__).resolve().parents[1]
R = ROOT / "reports"
BOARD = R / "board_60mhz"
OLD = R / "board_links"
C = R / "competition"
B = R / "blind30"
TEXT = (ROOT / "paper/text.md").read_text()


def check_manifest(path, count, base=ROOT):
    entries = path.read_text().splitlines()
    names = set()
    for line in entries:
        digest, name = line.split("  ", 1)
        assert name not in names and sha256((base/name).read_bytes()).hexdigest() == digest, name
        names.add(name)
    assert len(names) == count, path
    return names


def rows(path):
    return [json.loads(s) for s in path.read_text().splitlines()]


def table(path):
    return list(csv.DictReader(path.read_text().splitlines()))


def require_row(*items):
    row = "|" + "|".join(map(str, items)) + "|"
    assert row in TEXT.splitlines(), row


def board_inputs(names):
    """Validate released metadata, loader streams and the peer cases against the logs."""
    sys.path.insert(0, str(ROOT/"tools"))
    try:
        from omega import crc32
    finally:
        sys.path.pop(0)

    assert "bitstreams.sha256" in names
    lines = (BOARD/"bitstreams.sha256").read_text().splitlines()
    targets = {"arty_" + name + "_60mhz.bit" for name in ("bus", "can", "usb", "arp", "link", "veto")}
    assert len(lines) == 6 and all(re.fullmatch(r"[0-9a-f]{64}  arty_[a-z]+_60mhz\.bit", x)
                                   for x in lines), "invalid bitstream digest row"
    assert {x[66:] for x in lines} == targets and len({x[:64] for x in lines}) == 6

    files = {"arp": "arp_cases.json", "can": "can_cases_60.json", "usb": "usb_cases_60.json",
             "link": "link60_frames.json", "veto": "veto60_frames.json"}
    assert {n for n in names if n.startswith("inputs/")} == {"inputs/" + f for f in files.values()}
    data = {}
    for key, filename in files.items():
        runner = (BOARD/"scripts"/f"pi3_{key}_60.py").read_text()
        assert f'Path("{filename}")' in runner, key
        data[key] = json.loads((BOARD/"inputs"/filename).read_text())

    assert set(data["veto"]) == {"clean", "fault"}
    streams = [data["link"], *data["veto"].values()]
    assert [len(batch) for batch in streams] == [142, 108, 108]
    for key, count in (("arp", 23), ("can", 39), ("usb", 4)):
        assert len(data[key]) == count, key
        streams.extend(c["frames"] for c in data[key])
    for stream in streams:
        assert all(re.fullmatch(r"[0-9a-f]{12}", h) for h in stream)
        assert stream[0] == "500000000000" and stream[-1] in ("400000000007", "40000000000f")
        assert all(h[0] in "12" for h in stream[1:-2])
        assert stream[-2] == "3000%08x" % crc32(int(h, 16) for h in stream[1:-2])

    arp = rows(BOARD/"pi3-arp-60mhz-10mbps.jsonl")
    assert len(arp) == len(data["arp"])
    for case, record in zip(data["arp"], arp):
        assert all(case[k] == record[k] for k in ("name", "local_mac", "local_ip", "stretch", "req_hex"))
        assert case["expect_reply_hex"] == record["reply_hex"], case["name"]
    can = rows(BOARD/"pi3-can-60mhz.jsonl")
    assert len(can) == len(data["can"])
    for case, record in zip(data["can"], can):
        assert all(case[k] == record[k] for k in ("name", "dlc", "expected_ack"))
        assert case["id"] == int(record["id"], 16)
        assert int(case["seq"], 2) == int(record["record"]["sent"], 16), case["name"]
    usb = rows(BOARD/"pi3-usb-60mhz.jsonl")
    polls = [(img, tx) for img in data["usb"] for tx in img["txns"]]
    assert len(usb) == len(polls) == 72
    for (img, tx), record in zip(polls, usb):
        assert (img["name"], img["addr"], img["ep"]) == (record["image"], record["addr"], record["ep"])
        assert tx["name"] == record["txn"]
        pid = tx["expect_pid"]
        expected = None if pid is None else {"pid": f"0x{pid:02x}", "data_hex": tx["expect_data_hex"]}
        assert expected == record["decoded"], record["txn"]
    print(f"PASS six digest entries, five input files, {len(streams)} loader CRCs and peer case comparisons")


def archive():
    for folder, count in (("board", 21), ("board_links", 22)):
        check_manifest(R/folder/"evidence.sha256", count, R/folder)
    board_inputs(check_manifest(BOARD/"evidence.sha256", 52, BOARD))
    for folder, count in (("competition", 65), ("blind30", 160), ("extensions", 11),
                          ("feed_bench", 9), ("tt_bringup", 4), ("tt_mux_timing", 7)):
        check_manifest(R/folder/"evidence.sha256", count)
    check_manifest(R/"design.sha256", 185)
    check_manifest(B/"attempt1/manifest.sha256", 30, B/"attempt1")
    for script in ("board_audit.py", "bench/audit_results.py", "priority3/results.py",
                   "../docs/figures/pi3.py"):
        args = ["--check"] if script.endswith("pi3.py") else []
        subprocess.run([sys.executable, ROOT/"verification"/script, *args],
                       cwd=ROOT, stdout=subprocess.DEVNULL, check=True)
    print("PASS manifests, sealed replies, board and campaign audits, figures")


def campaigns():
    trials = [line.split() for line in (C/"stream.log").read_text().splitlines()
              if line[:1].isdigit()]
    assert len(trials) == 35 and len({t[0] for t in trials}) == 8
    assert sum(t[0]=="256" for t in trials) == 4
    assert "10049 programs, 3223000 cycles, 33 operations" in (C/"reference-timers.log").read_text()
    assert "transactions=100000 bits_each_way=800000 cycles=30547008" in (C/"spi.log").read_text()
    fabric = (C/"fabric.log").read_text()
    assert all(s in fabric for s in ("100005 fabric", "133758", "133352", "406", "72306", "routes=16"))
    for log in C.glob("containment-*.log"):
        assert "trigger_to_irq={9: 2000, 12: 500}" in log.read_text()
    snapshot = {int(r["cycle"]):r for r in table(C/"concurrent.csv")}
    assert int(snapshot[2189]["oe"]) & 128 and not int(snapshot[2197]["oe"]) & 128
    assert snapshot[2197]["irq"] == "1"
    assert "irq=2197 trace=2c100575" in (C/"concurrency.log").read_text()
    stats = (C/"priority3/summary.log").read_text().splitlines()[1:7]
    for entry in stats:
        name, total, killed, survived, equivalent, *errors = entry.split()
        assert int(total)==int(killed)+int(equivalent) and not any(map(int, errors))
        require_row(name.title(), f"{int(total):,}", f"{int(killed):,}", equivalent, survived)
    raw, audit = table(B/"raw_summary.csv"), table(B/"spec_audit/summary.csv")
    assert len(raw)==len(audit)==30 and {r["id"] for r in raw}=={r["id"] for r in audit}
    assert tuple(sum(int(r[k]) for r in raw) for k in ("raw_pass","cases","cases_passed"))==(15,123,89)
    assert all(r["passed"]==r["cases"] for r in audit)
    assert sum(int(r["passed"]) for r in audit)==123
    assert sum(int(r["controls_rejected"]) for r in audit)==len(rows(B/"spec_audit/controls.jsonl"))==39
    assert (R/"meta-check.txt").read_text().count("DETECTED |")==8
    assert (ROOT/"formal/bounds/results.txt").read_text().count("relaxed-premise counterexample SAT")==4
    pairs = (R/"extensions/concurrent.txt").read_text()
    assert pairs.count("clocks=8680")==8 and "PASS 8 matched pairs" in pairs
    print("PASS campaign counts, mutation table, two grades and matched-pair records")


def physical():
    final = json.loads((R/"final-checks.json").read_text())
    assert final["inputs_sha256"]["gds"] in TEXT
    assert final["checks"]["full_lvs"]=="FAIL" and final["checks"]["boundary_lvs"]=="PASS"
    assert final["power_grid"]==dict(VGND="PASS",VPWR="FAIL",VPWR_obstruction_warnings=49,
                                     source_Metal4_intersections=0)
    checks=ElementTree.parse(R/"final-precheck.xml").findall(".//testcase")
    assert len(checks)==10 and all(len(t)==0 for t in checks)
    assert all(final["physical"][key]==0 for key in (
        "route__drc_errors","post_fill_antenna_pins","post_fill_antenna_nets"))
    labels = ("Slow, 1.08 V, 125 °C", "Typical, 1.20 V, 25 °C", "Fast, 1.32 V, -40 °C")
    derate=(R/"board/sta_derate_check/README.md").read_text()
    last=table(R/"extracted.csv")[-3:]
    assert len(labels) == len(final["extracted"]) == len(last) == 3
    for label, record, original in zip(labels, final["extracted"], last):
        _,period,corner,setup,hold,*violations=record
        assert period==16.666 and not any(violations)
        assert original["corner"]==corner and float(original["setup_ns"])==setup
        assert float(original["hold_ns"])==hold
        values = [f"{x:+.6f}" for x in (setup,hold,hold+0.150)]
        assert all(value in derate for value in values)
        require_row(label,*values)
    timed=(C/"timed.log").read_text()
    assert all(d in timed for k,d in final["inputs_sha256"].items() if k.startswith("nom_") or k=="gds")
    assert timed.count("PASS SPI target 257 frames") >= 3
    print("PASS GDS identifier, precheck, failure status, extracted and sensitivity tables")


def fpga():
    records={"Bus":C/"arty-bus.json", "Link":R/"arty-link.json",
             "CAN":OLD/"builds/arty_can_result.json", "ARP":OLD/"builds/arty_arp_peer_result.json",
             "USB":OLD/"builds/arty_usb_peer_result.json", "Veto":None}
    io_counts = {"Bus": (7, 9), "Link": (10, 9), "CAN": (8, 7),
                 "Veto": (6, 5), "ARP": (5, 5), "USB": (5, 5)}
    zero_checks = ("no_clock", "constant_clock", "pulse_width_clock",
                   "unconstrained_internal_endpoints", "multiple_clock", "generated_clocks",
                   "loops", "partial_input_delay", "partial_output_delay", "latch_loops")
    for name, path in records.items():
        inputs, outputs = io_counts[name]
        expected = dict.fromkeys(zero_checks, 0)
        expected.update(no_input_delay=inputs, no_output_delay=outputs)
        suffix = "_peer" if name in ("ARP", "USB") else ""
        wrapper = (BOARD/"wrappers"/f"arty_{name.lower()}{suffix}_60.v").read_text()
        assert ".MULT(9),.DIVIDE(15)" in re.sub(r"\s+", "", wrapper)
        if name == "ARP":
            assert json.loads(path.read_text())["target_MHz"] == 36
        if path:
            freq=json.loads(path.read_text())["fmax_MHz"]["clk"]["achieved"]
        else:
            # The 25 MHz veto build retains a summary only.
            freq=44.42
            assert "44.42 MHz" in (R/"board/README.md").read_text()
        slacks=[]
        for check in ("Setup","Hold"):
            file=BOARD/"timing"/f"arty_{name.lower()}_timing_{check.lower()}.rpt"
            report=file.read_text()
            assert "Vivado v.2026.1" in report and "16.667" in report and "60.000" in report
            assert re.search(r"^ +raw +\{[^}]+\} +16\.667 +60\.000 *$", report, re.M), file
            # Both the contents and the detailed check_timing section report each count.
            checks = Counter((k, int(n)) for k, n in re.findall(r"checking (\w+) \((\d+)\)", report))
            assert checks == Counter({item: 2 for item in expected.items()}), file
            match=re.search(r"^"+check+r" +: +0 +Failing Endpoints, +Worst Slack +([0-9.]+)ns",report,re.M)
            assert match,file
            slacks.append(float(match[1]))
        estimate=1000/(1000/60-slacks[0])
        require_row(name, f"{freq:.2f}", f"{estimate:.2f}", *(f"{x:+.3f}" for x in slacks),
                    f"{inputs} / {outputs}")
    print("PASS all 12 post-route reports, clock targets, slacks, projections and check_timing counts")


def transactions():
    link=rows(BOARD/"pi3-link-60mhz.jsonl")
    choices=Counter((r["baud"]>1250000,r["verdict"]) for r in link if r["kind"]=="sweep")
    assert choices=={(False,"PASS"):12,(True,"PASS"):1,(True,"REJECT"):4}
    assert sum(r["inject"] for r in link)==6
    for r in rows(BOARD/"pi3-veto-60mhz.jsonl"):
        p=r["peer"]
        assert p["i2c_acks"]==0 and p["i2c_stops"]==1 and p["max_scl_gap"]==303
        if r["fault"]:
            assert r["trace_word"]=="0x2c180613" and not p["p7_forbidden_seen"]
    for folder,clock,offset in ((OLD,72,2),(BOARD,120,4)):
        can=[r for path in folder.glob("pi3-can-*.jsonl") for r in rows(path)]
        assert len(can)==(42 if clock==72 else 39) and sum(r["expected_ack"] for r in can)==16
        for row in can:
            c=row["record"]
            assert row["ok"] and c["width"]==clock*row["expected_ack"]
            assert int(c["returned_a"],16)==int(c["returned_b"],16)==int(c["sent"],16)&~int(c["ack"],16)
            if row["expected_ack"]:
                assert c["first"]==(c["cells"]-10)*clock+offset
                assert c["last"]-c["first"]+1==clock
                assert int(c["ack"], 16) == 1 << 9
                assert int(c["returned_a"], 16) & (1 << 8), "ACK delimiter sampled dominant"
        usb=rows(next(folder.glob("pi3-usb-*.jsonl")))
        assert len({r["image"] for r in usb})==4
        assert Counter((r["decoded"] or {}).get("pid") for r in usb)=={None:44,"0xc3":12,"0x4b":8,"0x5a":8}
        assert all(r["ok"] and r["capture"]["align_err"]==r["capture"]["glitch_cnt"]==0 for r in usb)
        assert {r["capture"]["turnaround_clk"] for r in usb}==({0,85,86,87} if clock==72 else {0,141,142,143})
    arp=(BOARD/"pi3-arp-60mhz-10mbps.jsonl").read_bytes()
    assert arp==(OLD/"pi3-arp-36mhz.jsonl").read_bytes()
    print("PASS UART scoring, veto observations, ACK positions, USB counts and identical ARP logs")


if __name__=="__main__":
    archive()
    campaigns()
    physical()
    fpga()
    transactions()
