"""Offline checks for the 36 MHz pi3 records and the archived CAN wrapper bench."""
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from zlib import crc32

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "reports/board_links"
sys.path.insert(0, str(ROOT / "tools"))
from can_rx import receiver
from omega import image, pin

if not __debug__:
    raise RuntimeError("Run with Python assertions enabled")


def records(name):
    rows = [json.loads(s) for s in (ARCHIVE / name).read_text().splitlines()]
    assert all(r["ok"] is True for r in rows)
    return rows


def audit():
    manifest = (ARCHIVE / "evidence.sha256").read_text().splitlines()
    assert len(manifest) == 22
    for line in manifest:
        digest, name = line.split("  ", 1)
        assert sha256((ARCHIVE / name).read_bytes()).hexdigest() == digest, name
    can = records("pi3-can-mode1.jsonl") + records("pi3-can-mode1-sweep.jsonl")
    assert len(can) == 42 and sum(r["expected_ack"] for r in can) == 16
    for row in can:
        c = row["record"]
        assert all(row["checks"].values()) and c["width"] == 72 * int(row["expected_ack"])
        assert c["flags"] == 1 and c["cycles"] == c["cells"] * 72
        ack = int(c["ack"], 16)
        assert ack.bit_count() == int(row["expected_ack"])
        assert int(c["returned_a"], 16) == int(c["returned_b"], 16) == int(c["sent"], 16) & ~ack
    print("36 MHz CAN 42 records, 16 ACK, 26 silent, both loopback samples checked")
    usb = records("pi3-usb-ls.jsonl")
    assert len(usb) == 72 and sum(r["decoded"] is not None for r in usb) == 28
    for row in usb:
        c = row["capture"]
        assert c["glitch_cnt"] == c["align_err"] == 0
        if row["decoded"] is not None:
            assert c["turnaround_clk"] in (85, 86, 87) and c["cap_cells"] > 0
        else:
            assert c["turnaround_clk"] == c["cap_cells"] == c["active_clk"] == 0
    print("36 MHz USB 72 records, 28 replies, 44 silent, turnaround and flags checked")
    arp = records("pi3-arp-36mhz.jsonl")
    assert len(arp) == 23 and sum(bool(r["reply_hex"]) for r in arp) == 6
    for row in arp:
        if row["reply_hex"]:
            b = bytes.fromhex(row["reply_hex"])
            assert len(b) == 72 and crc32(b[8:-4]) == int.from_bytes(b[-4:], "little")
    print("36 MHz ARP 23 records, 6 reply FCS checked, 17 silent")
    return {r["name"]: r["record"] for r in can}


def stimulus(record):
    # Recreate the sent cells only. Neither the recorded return nor the ACK
    # enters the firmware. Keep P7 active for exactly 72 clocks per bit.
    bits = format(int(record["sent"], 16), f"0{record['cells']}b")
    code, cfg = receiver(72)
    cfg.append((0, 7, pin(2, "pp")))
    tx = ["delay 200"]
    for b in bits:
        tx += ["pin 7 " + ("high" if b == "1" else "low") + " @64", "delay 8"]
    code[2] = "\n".join(tx + ["pin 7 z", "halt"])
    words = image(code, cfg)
    # The archived fixture sends exactly 413 words from a 512-entry memory.
    assert len(words) <= 413
    words = [0] * (413 - len(words)) + words + [0] * 99
    return "".join(f"{w:012x}\n" for w in words)


def replay(cases, work):
    names = ("valid_hello", "bad_crc_bit0")
    for label, name in zip(("good", "bad"), names):
        (work / f"can_sim_{label}.hex").write_text(stimulus(cases[name]))
    exe = work / "capture.vvp"
    subprocess.run(["iverilog", "-g2012", "-Isrc", "-DSIM", "-s", "tb", "-o", exe,
                    *sorted((ROOT / "src").glob("*.v")),
                    "fpga/sram.v", "fpga/arty_clock.v", "fpga/arty_can.v",
                    ARCHIVE / "wrappers/arty_can_tb.v"], cwd=ROOT, check=True)
    log = subprocess.check_output(["vvp", exe], cwd=work, text=True)
    assert "PASS arty_can_tb" in log and "FAIL" not in log, log
    chunks = log.split("CASE ")[1:]
    assert len(chunks) == len(names)
    for chunk, name in zip(chunks, names):
        observed = dict(re.findall(r"(\w+)\s*=([0-9a-f]+)", chunk))
        board = cases[name]
        for k in ("cells", "strobes", "cycles", "width"):
            assert int(observed[k]) == board[k]
        for k, field in (("sent", "sent"), ("reta", "returned_a"), ("ack", "ack"), ("dec", "decoded")):
            assert int(observed[k], 16) == int(board[field], 16)
        first = int(observed["first"])
        assert int(observed["last"]) - first == board["last"] - board["first"]
        if board["width"]:
            assert first // 72 == board["first"] // 72
            print(f"{name} first ACK clock in simulation {first}, on pi3 {board['first']}")
        else:
            assert first == board["first"] == 65535
        print(f"{name} simulated cells and returned data match, ACK width {board['width']}")


if __name__ == "__main__":
    cases = audit()
    with TemporaryDirectory() as directory:
        replay(cases, Path(directory))
