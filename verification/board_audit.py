"""Offline audit of the recorded pi3 bursts and 128-bit concurrent captures."""
from collections import Counter
from pathlib import Path
import json

ROOT = Path(__file__).resolve().parents[1]
BOARD = ROOT / "reports/board"
LINK = "fd00d3d011474d60d0ba2241a882c70bc431789b51f86dfe17a31de60e14537c"
VETO = "ac8539bfe272fbe4d161cc8f6301d7045a4748c0d5ad306fe3db76dcc9b85147"
REJECT = 0x9bbd0050
CLOCK = 25_000_000
MIN_BIT = 2 * 24
MODES = ("clean", "flip19", "recovery")
PATTERN = "0123456789abcdef"  # Constant in both cliff sweep scripts.


def require(ok, where):
    if not ok:
        raise ValueError(where)


def capture(name):
    path = BOARD / f"pi3-{name}.jsonl"
    rows = list(map(json.loads, path.read_text().splitlines()))
    if name != "cliff-fine":
        header = rows[0]
        image = VETO if name == "concurrent-veto" else LINK
        require(header["event"] == "start" and header["board"] == "pi3"
                and header["bitstream_sha256"].removeprefix("already_flashed_") == image
                and rows[-1]["event"] == "complete", name)
    return rows


def crc(data):
    # Non-reflected CRC-32/MPEG-2. Independent of the host zlib implementation.
    reg = 0xffffffff
    for byte in data:
        reg ^= byte << 24
        for _ in range(8):
            reg = ((reg << 1) ^ (0x04c11db7 if reg & 0x80000000 else 0)) & 0xffffffff
    return reg


def value(x):
    return x if type(x) is int else int(x, 16)


def check_burst(row, payload):
    baud = row["baud"]
    data = bytearray.fromhex(payload)
    require(len(data) == 8, "payload length")
    mode = row.get("mode", "clean")
    require(mode in MODES, "unknown mode")
    source = crc(data)
    if mode == "flip19":
        data[2] ^= 0x10
    answer = (source, crc(data))
    fields = ("src", "ret") if "src" in row else ("source_crc", "readback_crc")
    observed = tuple(value(row[k]) for k in fields)
    status = value(row["status"])
    accepted = baud * MIN_BIT <= CLOCK
    if accepted:
        require(status == (0x90 if baud == 4800 else 0x10), f"status at {baud}")
        require(observed == answer, f"CRC mismatch at {baud}")
    else:
        require(status == REJECT and observed == (0xffffffff,) * 2, f"reject at {baud}")
    if "exp_source_crc" in row:
        require((row["exp_source_crc"], row["exp_readback_crc"]) == answer, "host CRC")
    if "ok" in row:
        require(row["ok"] is accepted, "logged verdict")
    else:
        labels = ("pass", "endurance_pass") if accepted else ("mismatch",)
        require(row["event"] in labels, "logged verdict")
    return accepted


def bursts():
    counts = Counter()
    rates = {}
    for name, groups in [("bitbang-1g", 1), ("bitbang-7g", 7), ("bitbang-42g", 42),
                         ("rate-ceiling", 14), ("cliff-fine", 0), ("extended", 350)]:
        rows = capture(name)
        pattern = PATTERN
        if name == "cliff-fine":
            records = rows
            require(len(records) == 7, name)
        elif name == "rate-ceiling":
            require([r["raw_reply"] for r in (rows[1], rows[2], rows[-2])] ==
                    ["000000000000", "4f4d00000000", "000000000000"], "arm probes")
            pattern = rows[0]["payload"]
            records = rows[3:-2]
            require([(r["baud"], r["mode"]) for r in records] ==
                    [(baud, mode) for baud in rows[0]["bauds"] for mode in MODES]
                    and len(records) == 3 * groups, name)
        elif name == "extended":
            require(rows[1]["disarm"] == rows[-1]["final_disarm"] == "000000000000"
                    and rows[1]["arm"] == "4f4d00000000", "extended probes")
            records = [r for r in rows if "baud" in r]
            require(Counter(r["event"] for r in records) ==
                    {"corner": 72, "cliff": 11, "endurance_pass": 3 * groups}, name)
            corners = {(r["baud"], r["data"], r["mode"]) for r in records
                       if r["event"] == "corner"}
            require(len(corners) == 72 and len({d for _, d, _ in corners}) == 8
                    and {b for b, _, _ in corners} == {115200, 460800, 500000}, "corners")
            # Two paired rows store only status and the live runner's verdicts.
            pairs = [r for r in rows[2:-1] if "baud" not in r]
            require(len(pairs) == 2, "recovery pair count")
            for r, phase, good, status in zip(pairs, ("reject", "wrap"), (False, True),
                                               (REJECT, 0x90)):
                require(r["event"] == "recovery_after_" + phase
                        and r[phase + "_ok"] is good and value(r[phase + "_status"]) == status
                        and r["recovery_ok"] and value(r["recovery_status"]) == 0x10, phase)
                counts["status_only", good] += 1
                counts["status_only", True] += 1
        else:
            records = rows[1:-1]
            require(len(records) == rows[-1]["completed_bursts"] == 3 * groups, name)
        grouped = [r for r in records if "group" in r]
        if name.startswith("bitbang-") or name == "extended":
            require([(r["group"], r["mode"]) for r in grouped] ==
                    [(g, m) for g in range(groups) for m in MODES], "group sequence")
            for i in range(0, len(grouped), 3):
                require(len({(r["baud"], r["data"]) for r in grouped[i:i+3]}) == 1,
                        "changing group data")
        for r in records:
            good = check_burst(r, r.get("data", pattern))
            counts["full", good] += 1
            if name in ("cliff-fine", "rate-ceiling") or r.get("event") == "cliff":
                require(rates.setdefault(r["baud"], good) is good, "inconsistent sweep")
    require(counts == {("full", True): 1306, ("full", False): 26,
                       ("status_only", True): 3, ("status_only", False): 1}, counts)
    require(max(b for b in rates if rates[b]) == 520000 and
            min(b for b in rates if not rates[b]) == 525000, "baud bracket")
    return rates


def concurrent():
    rows = capture("concurrent-veto")
    require(len(rows) == 14 and rows[-1]["passed"] == rows[-1]["total"] == 12, "case count")
    # Ordered payloads in veto_wrapper/pi3_veto_run.py. Reconstruct the entire
    # packet from the test stimulus and the bit fields in arty_veto.v.
    vectors = [(115200, "c739a5"), (230400, "5ae11e"), (460800, "b6d24b"), (57600, "738c2f")]
    for i, (baud, data) in enumerate(vectors):
        for j, payload in enumerate(bytes.fromhex(data)):
            r = rows[1 + i * 3 + j]
            fault = j == 1
            phase = ("clean", "veto", "recovery")[j]
            require(r["event"] == "pass" and r["case"].split("_")[0] == phase
                    and r["baud"] == baud and r["fault"] is fault
                    and value(r["data"]) == payload, f"stimulus at {baud}")
            flags, cycle, tail = (0xef, 82, 4) if fault else (0xe8, 0, 0)
            # 0x13 = one STOP, both ACK samples low, all SPI enables, UART seen.
            raw = f"5654a5c325a4{payload:02x}{flags:02x}{cycle:04x}1313{303:04x}{tail:04x}"
            peer = r["peer"]
            require(peer["raw_hex"] == raw and value(r["omega_status"]) ==
                    (0x20000054 if fault else 0x94), f"peer packet at {baud}")
            require(value(peer["spi_reply"]) == 0xa5c325 and value(peer["i2c_addr"]) == 0xa4
                    and value(peer["i2c_data"]) == payload and peer["irq_cycle"] == cycle
                    and peer["max_scl_gap"] == 303 and peer["i2c_stops"] == 1
                    and peer["i2c_acks"] == 0 and not peer["p7_forbidden_seen"]
                    and all(peer[k] is fault for k in ("irq_seen", "irq_during_i2c", "irq_during_spi")),
                    "peer decode")
            if fault:
                word = value(r["trace_word"])
                require(word == 0x2c180613 and (word >> 28, word >> 26 & 3, word >> 18 & 255)
                        == (2, 3, 6), "trace attribution")


if __name__ == "__main__":
    rates = bursts()
    concurrent()
    print("pi3 valid 1309 (1306 CRC pairs + 3 status-only), rejected 27 (26 full + 1 status-only)")
    print("pi3 concurrent 12/12 packets, 4/4 veto traces, 520000 pass / 525000 reject")
    from board_plot import chart
    require((BOARD / "pi3-cliff.svg").read_text() == chart(rates), "SVG differs from logs")
    print("SVG matches sweep logs")
