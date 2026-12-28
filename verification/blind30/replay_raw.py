"""Replay the original scorer and measure window offsets. Diagnostic only."""
import argparse
import hashlib
import json
from pathlib import Path

from exam import ARCHIVE, ROOT, capture, committed, inputs, save
import challenge


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, help="fresh directory instead of comparison")
    args = parser.parse_args()
    lines = (ARCHIVE / "originals.sha256").read_text().splitlines()
    files = set()
    for line in lines:
        digest, name = line.split("  ", 1)
        committed(ROOT / name, digest)
        files.add(ROOT / name)
    folders = ("attempt1", "public", "private", "reference", "results_attempt1")
    assert len(files) == len(lines) == 153
    assert files == {f for d in folders for f in (ARCHIVE / d).iterdir() if f.is_file()}

    summary = ["id,raw_pass,cases,cases_passed,window_lo_minus_ref,window_hi_minus_ref"]
    rows = []
    passed = cases_passed = 0
    for _, reply, stimuli in inputs():
        key = reply["id"]
        vector_path = ARCHIVE / "private" / (key + ".vectors.json")
        vectors = json.loads(vector_path.read_bytes())
        original = ARCHIVE / "results_attempt1" / (key + ".result.json")
        result = dict(firmware_sha256=sha(ARCHIVE / "attempt1" / (key + ".reply.json")),
                      vectors_sha256=sha(vector_path))
        result.update(challenge.score(reply, vectors))
        if json.dumps(result, indent=2).encode() != original.read_bytes():
            raise ValueError(f"Raw result differs for {key}")
        passed += result["passed"]
        count = sum(s == "pass" for s in result["results"].values())
        cases_passed += count

        # References are used only here, after the raw replay. The public
        # contract checker never imports this file or the original scorer.
        ref = json.loads((ARCHIVE / "reference" / (key + ".reply.json")).read_bytes())
        assert ref["id"] == key
        offsets = set()
        for case in vectors["cases"]:
            name = case["name"]
            attempt = capture(reply, stimuli[name])
            baseline = capture(ref, stimuli[name])
            changes = baseline["transitions"]
            assert len(changes) == len(case["edges"])
            for (lo, hi, mask, value), (t, oe, driven) in zip(case["edges"], changes):
                assert (oe, driven) == (mask, value)
                offsets.add((lo - t, hi - t))
            rows.append(dict(id=key, case=name, raw=result["results"][name],
                             attempt=attempt["transitions"], reference=changes))
        (lo_hi,) = offsets
        summary.append(f"{key},{int(result['passed'])},{len(stimuli)},{count},{lo_hi[0]},{lo_hi[1]}")
    save({"raw_summary.csv": "\n".join(summary) + "\n",
          "comparison.jsonl": "".join(json.dumps(row, separators=(",", ":")) + "\n"
                                      for row in rows)}, args.out)
    print(f"Raw: {passed}/{len(summary)-1} tasks, {cases_passed}/{len(rows)} cases. "
          "All original result files reproduced byte for byte.")


if __name__ == "__main__":
    main()
