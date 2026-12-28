"""Recompute the post-unseal public-contract audit. No reference or raw scores."""
import argparse
import json
from pathlib import Path

from contracts import expected
from exam import capture, inputs, pins, save


def check_configuration(task, reply):
    """Verify static lane, pad ownership, electrical mode and period bounds."""
    lanes = {21: 2, 22: 2, 23: 3, 24: 3, 25: 2}.get(task, 1)
    assert set(reply["programs"]) == {str(i) for i in range(lanes)}
    pp = pins.pin(0, "pp")
    od = pins.pin(0, "od")
    rules = {
        5: {3: pins.pin(0, "od", 64)}, 12: {2: od}, 13: {1: pp, 2: pp},
        14: {0: pp, 1: pp, 2: od}, 15: {0: pp, 1: pp},
        22: {0: pp, 1: pins.pin(1, "pp")},
    }.get(task, {2: pins.pin(lanes - 1, "pp")})
    if task in (16, 17, 19):
        lo, hi = {16: (16, 200), 17: (20, 250), 19: (40, 220)}[task]
        rules[32] = (hi << 16) | lo
    assert sorted(reply["configuration"]) == sorted([0, k, v] for k, v in rules.items())


def project(trace, mask):
    previous = (0, 0)
    for t, oe, value in trace:
        now = (oe & mask, value & mask)
        if now != previous:
            yield t, *now
            previous = now


def violations(task, plan, run, *, exact=False):
    if run["uo_1_7_or"]:
        yield "IRQ or UO1-7 activity"
    if run["final"] != (0, 0):
        yield "not released"
    if run["status"] & ~128 != 0x10:
        yield "bad halt status"
    trace = run["transitions"]
    if not plan and trace:
        yield "expected silence"
        return
    if task == 22 and any(oe & ~3 for _, oe, _ in trace):
        yield "unassigned pad"
    for mask in sorted({b["mask"] for b in plan}):
        edges = list(project(trace, mask))
        cursor = 0
        launches = []
        for burst in plan:
            if burst["mask"] != mask:
                continue
            changes = burst["changes"]
            seen = edges[cursor:cursor + len(changes)]
            cursor += len(changes)
            if len(seen) != len(changes):
                yield "missing transitions"
                return
            start = seen[0][0]
            launches.append(start)
            lo, hi = burst["launch"]
            if not lo <= start <= hi:
                yield f"launch {start} outside [{lo}, {hi}]"
            previous_t = previous_offset = 0
            for want, (t, oe, driven) in zip(changes, seen):
                if (oe, driven) != want[1:]:
                    yield f"wrong drive at {t}"
                    break
                if task == 9 and not exact:
                    # b09 permits +/-2 per bit. Consecutive equal symbols
                    # have one observable run, so combine their bounds.
                    if want[0]:
                        cells = (want[0] - previous_offset) // 80
                        if not 78 * cells <= t - previous_t <= 82 * cells:
                            yield f"run {t - previous_t} outside {cells} cells at 80 +/-2"
                            break
                    previous_t, previous_offset = t, want[0]
                elif t - start != want[0]:
                    yield f"relative edge {t - start} expected {want[0]}"
                    break
        if cursor != len(edges):
            yield "extra transitions"
        if task == 24 and launches[1] - launches[0] < 2 * 16 + 16:
            yield "short inter-token release"
        if task == 25 and launches[1] - launches[0] != plan[1]["trigger"] - plan[0]["trigger"]:
            yield "changed inter-frame gap"


# Single edits to actual assembly in memory. Every control is assembled, loaded
# and simulated on every input for its task. Compilation errors abort the audit.
EDITS = {
    1: (0, "after 30", "after 29"), 2: (0, "@12", "@11"),
    3: (0, "high @8", "high @9"), 4: (0, "after 49", "after 48"),
    5: (0, "if 4 1", "if 4 0"), 6: (0, "@10", "@11"),
    7: (0, "@12", "@13"), 8: (0, "high @16", "low @16"),
    9: (0, "invert", "nop"), 10: (0, "@12", "@13"),
    11: (0, "pin 2 high", "pin 2 low"), 12: (0, "imm 195", "imm 194"),
    13: (0, "msb pp @8", "lsb pp @8"), 14: (0, "low @64", "low @63"),
    15: (0, "imm 60", "imm 61"), 16: (0, "adapt 1", "adapt 0"),
    17: (0, "adapt 0", "adapt 1"), 18: (0, "after 60", "after 59"),
    19: (0, "swap", "invert"), 20: (0, "@12", "@13"),
    21: (0, "imm 90", "imm 91"), 22: (1, "@35", "@34"),
    23: (1, "invert", "nop"), 24: (1, "imm 3", "imm 1"),
    25: (1, "invert", "nop"), 26: (0, "@20", "@21"),
    27: (0, "after 150", "after 200"), 28: (0, "@30", "@31"),
    29: (0, "tick 40", "tick 80"), 30: (0, "@14", "@13"),
}
EXTRA = {
    1: [(0, "pin 2 low", "delay 24\npin 2 low"), (0, "pin 2 z", "delay 500"),
        (0, "pin 2 z", "pin 2 z\ndelay 500"), (0, "pin 2 low", "pin 3 low")],
    8: [(0, "delay 39", "delay 63")],
    9: [(0, "pin 2 low @64", "pin 2 low @61")],
    13: [(0, "pin 1 low @12", "pin 1 low @15")],
    19: [(0, "pin 2 low", "delay 25\npin 2 low")],
    21: [(1, "pp @40", "pp @43")],
}


def control(task, reply, cases, plans, edit):
    lane, old, new = edit
    code = reply["programs"].copy()
    source = code[str(lane)]
    assert old in source, (task, edit)
    code[str(lane)] = source.replace(old, new, 1)
    assert pins.assemble(source) != pins.assemble(code[str(lane)])
    failures = {}
    for name, pads in cases.items():
        obs = capture(dict(reply, programs=code), pads)
        errors = list(violations(task, plans[name], obs))
        if errors:
            failures[name] = errors
    assert failures, ("survived", task, edit)
    return dict(id=reply["id"], lane=lane, replace_first=old, with_text=new, rejected=failures)


def json_lines(rows):
    return "".join(json.dumps(r, separators=(",", ":")) + "\n" for r in rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, help="fresh directory instead of comparison")
    args = parser.parse_args()
    rows, controls = [], []
    summary = ["id,cases,passed,expected_silent,controls_rejected"]
    for task, reply, cases in inputs():
        check_configuration(task, reply)
        plans = {name: expected(task, pads) for name, pads in cases.items()}
        for name, pads in cases.items():
            run = capture(reply, pads)
            errors = list(violations(task, plans[name], run))
            if errors:
                raise ValueError((task, name, errors, plans[name], run))
            exact = not list(violations(task, plans[name], run, exact=True))
            rows.append(dict(id=reply["id"], case=name, cycles=len(pads), expected=plans[name],
                             observed=run, passed=True, exact_relative_timing=exact))
        edits = [EDITS[task], *EXTRA.get(task, [])]
        for edit in edits:
            controls.append(control(task, reply, cases, plans, edit))
        silent = sum(not p for p in plans.values())
        summary.append(f"{reply['id']},{len(cases)},{len(cases)},{silent},{len(edits)}")
    save({"spec_audit/cases.jsonl": json_lines(rows),
          "spec_audit/controls.jsonl": json_lines(controls),
          "spec_audit/summary.csv": "\n".join(summary) + "\n"}, args.out)
    print(f"Public contracts: {len(summary)-1} tasks, {len(rows)} cases passed, "
          f"{len(controls)} broken programs rejected")


if __name__ == "__main__":
    main()
