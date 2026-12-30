#!/usr/bin/env python3
"""Unseals truth.json after SHA-256 verification and scores blind predictions honestly."""
import hashlib, json, pathlib, sys

d = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "blind_out")
def check_sha(fname, sha_fname):
    exp = (d / sha_fname).read_text().split()[0]
    got = hashlib.sha256((d / fname).read_bytes()).hexdigest()
    assert exp == got, f"SHA mismatch for {fname}: {got} != {exp}"
    print(f"SEAL OK: {fname} ({got[:16]}...)")

check_sha("truth.json", "truth_sealed.sha256")
check_sha("raw_traces.jsonl", "raw_traces.sha256")
check_sha("predictions.jsonl", "predictions_sealed.sha256")

truth = {t["id"]: t for t in json.loads((d / "truth.json").read_text())}
preds = {p["id"]: p for p in (json.loads(l) for l in (d / "predictions.jsonl").read_text().splitlines() if l.strip())}

fam_ok = exact_ok = 0
by_fam = {}
for i in sorted(truth):
    t, p = truth[i], preds[i]
    tf = t["family"]
    by_fam.setdefault(tf, [0, 0, 0])
    by_fam[tf][0] += 1
    fmatch = (p["family"] == tf)
    ematch = fmatch
    if fmatch:
        if tf == "uart":
            ematch = (p.get("baud") == t["baud"] and p.get("byte") == t["byte"])
        elif tf == "pwm":
            ematch = (p.get("duty_pct") == t["duty_pct"] and abs(p.get("period_us", -1) - t["period_us"]) / t["period_us"] < 0.15)
        elif tf == "manchester":
            ematch = (p.get("byte") == t["byte"])
        elif tf == "pw_code":
            ematch = (p.get("word") == t["word"])
    if fmatch:
        fam_ok += 1
        by_fam[tf][1] += 1
    if ematch:
        exact_ok += 1
        by_fam[tf][2] += 1
    tag = "PASS" if ematch else ("FAM " if fmatch else "FAIL")
    print(f"[{tag}] #{i:02d} truth={t}  pred={p}")

print(f"\nFAMILY SCORE: {fam_ok}/{len(truth)}")
print(f"EXACT SCORE:  {exact_ok}/{len(truth)}")
for tf, (n, fo, eo) in sorted(by_fam.items()):
    print(f"  {tf:12s}: family {fo}/{n}, exact {eo}/{n}")
