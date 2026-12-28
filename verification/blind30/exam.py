"""Sealed inputs and pin capture shared by the two Blind-30 replays."""
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "verification/bench"))
import pins

ARCHIVE = ROOT / "reports/blind30"
PUBLIC = "e239e5f30d674ba6f2a5c55ea0aa19bf362c10ef07c3df8e1a3425eee4cf62c5"
FIRMWARE = "f8cdd5e14d78882f55713232dea755f93f5cd3f4ae0e2f72438c5a2c283b4873"


def committed(path, expected):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f"Digest mismatch for {path.name}")
    return data


def inputs():
    """Yield only task identity, sealed reply and named external pad stimuli."""
    public = ARCHIVE / "public"
    first = ARCHIVE / "attempt1"
    manifest = json.loads(committed(public / "manifest.json", PUBLIC))
    lines = committed(first / "manifest.sha256", FIRMWARE).decode().splitlines()
    hashes = {name: sha for sha, name in (line.split() for line in lines)}
    tasks = manifest["tasks"]
    assert manifest["frozen_target"] == "554737d"
    assert len(tasks) == len(lines) == len(hashes) == 30
    for i, task in enumerate(tasks, 1):
        key = task["id"]
        assert key.startswith(f"b{i:02}-")
        committed(public / task["brief"], task["brief_sha256"])
        filename = key + ".reply.json"
        reply = json.loads(committed(first / filename, hashes[filename]))
        vectors = json.loads(committed(ARCHIVE / "private" / (key + ".vectors.json"),
                                       task["vectors_sha256"]))
        assert reply["id"] == vectors["id"] == key
        cases = {}
        for case in vectors["cases"]:
            pads = b"".join(bytes([value]) * count for count, value in case["inputs"])
            cases[case["name"]] = pads
        assert len(cases) == len(vectors["cases"]) == task["case_count"]
        yield i, reply, cases


def capture(reply, pads):
    """Sample after each edge. A disabled pad has no observable drive value."""
    programs = {int(k): src for k, src in reply["programs"].items()}
    pins.boot(programs, reply["configuration"], pads[0])
    changes = []
    last = (0, 0)
    dedicated = 0
    for t, word in enumerate(pins.sample(pads)):
        dedicated |= (word >> 16) & 0xfe
        oe = (word >> 8) & 255
        state = (oe, word & oe)
        if state != last:
            changes.append((t, *state))
            last = state
    return dict(transitions=changes, final=last, uo_1_7_or=dedicated, status=pins.read())


def save(files, destination):
    """By default check archived bytes. Regeneration requires a fresh directory."""
    if destination is not None:
        destination.mkdir(parents=True, exist_ok=False)
    for name, contents in files.items():
        data = contents.encode()
        if destination is None:
            if (ARCHIVE / name).read_bytes() != data:
                raise ValueError(f"Replay differs from {name}")
        else:
            path = destination / name
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as out:
                out.write(data)
