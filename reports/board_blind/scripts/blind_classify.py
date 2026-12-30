#!/usr/bin/env python3
"""Independent blind signal classifier.

Reads ONLY raw_traces.jsonl (Omega's own 36 MHz hardware trace SRAM records).
NEVER reads truth.json or sealed_run.py. Writes predictions.jsonl + SHA-256.
"""
import argparse, hashlib, json, math, pathlib, statistics

STD_BAUDS = [19200, 38400, 57600, 115200, 230400, 460800]


def reconstruct_runs(entries, clock_hz, bit_idx, idle_val):
    """Return list of (level, duration_us) segments between real transitions on bit_idx."""
    dt_ns = 1e9 / clock_hz
    t_ns = 0.0
    prev = idle_val
    edges = []  # (time_us, new_level)
    for e in entries:
        delta = (e >> 8) & 0x3FF
        obs = e & 0xFF
        t_ns += (delta + 1) * dt_ns
        val = (obs >> bit_idx) & 1
        if val != prev:
            edges.append((t_ns / 1000.0, val))
            prev = val
    runs = []
    for i in range(len(edges) - 1):
        runs.append((edges[i][1], edges[i + 1][0] - edges[i][0]))
    return edges, runs


def decode_uart(edges, runs):
    if not edges or edges[0][1] != 0:
        return None
    t_start = edges[0][0]
    # Collect shortest run width (>= 1.5 us) as 1 bit period estimate, refined over all runs
    durs = [d for _, d in runs if d >= 1.5]
    if not durs:
        return None
    # Match against standard bauds by minimizing total integer-multiple rounding error
    best = None
    for baud in STD_BAUDS:
        bt = 1e6 / baud
        # Check start-to-end span fits inside one 8N1 frame (~9..10 bit times)
        errs = []
        tot_bits = 0
        for d in durs:
            k = max(1, round(d / bt))
            errs.append(abs(d - k * bt) / bt)
            tot_bits += k
        if tot_bits <= 9 and max(errs) < 0.20:
            # Prefer exact small-residual fit; when both 1x and 1/k baud match, prefer the finer baud matching exact edges.
            score = sum(errs) / len(errs) + (9 - tot_bits) * 0.002
            if best is None or score < best[0]:
                best = (score, baud, bt)
    if best is None:
        # Fallback: minimum duration = 1 bit
        est_bt = min(durs)
        baud = min(STD_BAUDS, key=lambda b: abs(1e6 / b - est_bt))
        bt = 1e6 / baud
    else:
        _, baud, bt = best

    def sample_at(t_us):
        lvl = 1  # idle high
        for et, ev in edges:
            if et <= t_us:
                lvl = ev
            else:
                break
        return lvl

    val = 0
    for i in range(8):
        bit = sample_at(t_start + (i + 1.5) * bt)
        val |= bit << i
    return {"family": "uart", "baud": baud, "byte": val, "edges": len(edges)}


def decode_gpio(edges, runs):
    if len(edges) == 0:
        return {"family": "idle", "edges": 0}
    if len(edges) <= 2:
        w = runs[0][1] if runs else 0.0
        return {"family": "glitch", "width_us": round(w, 1), "edges": len(edges)}

    highs = [d for lvl, d in runs if lvl == 1]
    lows = [d for lvl, d in runs if lvl == 0]
    rising = [t for t, lvl in edges if lvl == 1]
    periods = [rising[i + 1] - rising[i] for i in range(len(rising) - 1)]

    def cv(xs):
        return (statistics.pstdev(xs) / statistics.mean(xs)) if len(xs) >= 2 and statistics.mean(xs) > 0 else 0.0

    # 1. Check periodic PWM (>= 5 rising edges, uniform period AND uniform high width)
    if len(periods) >= 4 and len(highs) >= 5 and cv(periods) < 0.12 and cv(highs) < 0.15:
        per = statistics.median(periods)
        hi = statistics.median(highs)
        duty_raw = 100.0 * hi / per
        duty = min((25, 50, 75), key=lambda d: abs(d - duty_raw))
        return {
            "family": "pwm",
            "period_us": round(per, 1),
            "duty_pct": duty,
            "duty_raw_pct": round(duty_raw, 1),
            "edges": len(edges),
        }

    # 2. Check PW-code (fixed low gaps + bimodal high widths, ratio > 2.0x)
    # In pw_code: lows are all ~120 us (low CV), highs cluster cleanly into short vs long!
    if len(highs) == 6 and len(lows) >= 5 and cv(lows) < 0.25 and max(highs) / min(highs) > 2.0:
        thresh = (min(highs) + max(highs)) / 2.0
        word = 0
        for i, h in enumerate(highs):
            if h >= thresh:
                word |= 1 << i
        return {
            "family": "pw_code",
            "bits": 6,
            "word": word,
            "hi0_us": round(min(h for h in highs if h < thresh), 1),
            "hi1_us": round(min(h for h in highs if h >= thresh), 1),
            "edges": len(edges),
        }

    # 3. Otherwise Manchester IEEE 802.3 (0->10, 1->01; all runs ~1T or ~2T)
    all_durs = [d for _, d in runs]
    if all_durs:
        # Estimate half-bit T by trying standard/cluster candidates:
        med_min = sorted(all_durs)[0]
        # Fit T over {80, 100, 120} or continuous median of short cluster (< 1.45 * min)
        short = [d for d in all_durs if d < 1.45 * med_min]
        long_ = [d for d in all_durs if d >= 1.45 * med_min]
        T_ests = short + [d / 2.0 for d in long_]
        T = statistics.median(T_ests)
        # Re-refine once using T
        short = [d for d in all_durs if d < 1.5 * T]
        long_ = [d for d in all_durs if d >= 1.5 * T]
        T = statistics.median(short + [d / 2.0 for d in long_])

        # Reconstruct half-bit stream starting at edges[0]:
        # Note: if bit 0 is '0' (1->0), first edge is rising at t=0.
        # If bit 0 is '1' (0->1), line stayed LOW during first half [0..T], so first rising edge is at t=T!
        # We disambiguate cleanly using total half-bit count from first rising edge to end!
        t0 = edges[0][0]
        halfs = []
        for lvl, d in runs:
            k = max(1, round(d / T))
            halfs.extend([lvl] * k)
        # Note trailing final level might be 1 (if last bit was '1', line fell back to 0 at end edge)
        # Try offset 0 (bit0=0 -> starts with 10) vs offset 1 (prepend implicit leading 0 -> starts with 01)
        def try_decode(hlist):
            if len(hlist) < 16:
                return None
            val = 0
            for b in range(8):
                pair = (hlist[2 * b], hlist[2 * b + 1])
                if pair == (1, 0):
                    bit = 0
                elif pair == (0, 1):
                    bit = 1
                else:
                    return None
                val |= bit << b
            return val

        # Pad up to 2 trailing zeros because idle after last bit is 0
        cand0 = try_decode(halfs + [0, 0])
        cand1 = try_decode([0] + halfs + [0, 0])
        if cand0 is not None and len(halfs) in (15, 16, 17) and cand1 is None:
            word = cand0
        elif cand1 is not None and cand0 is None:
            word = cand1
        elif cand0 is not None:
            # Prefer exact transition-pair count: if leading half was missing, total half-bits observed == 15 (or 14 if last bit ended high? no, trailing low always present!)
            word = cand1 if (cand1 is not None and len(halfs) % 2 == 1 and edges[-1][1] == 0) else cand0
        else:
            word = None
        if word is not None:
            return {"family": "manchester", "half_us": round(T, 1), "byte": word, "halfs_seen": len(halfs), "edges": len(edges)}

    return {"family": "unknown", "edges": len(edges), "highs": [round(h, 1) for h in highs[:10]], "lows": [round(l, 1) for l in lows[:10]]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", default="blind_out/raw_traces.jsonl")
    ap.add_argument("--out", default="blind_out/predictions.jsonl")
    args = ap.parse_args()

    out_p = pathlib.Path(args.out)
    preds = []
    for line in pathlib.Path(args.raw).read_text().splitlines():
        rec = json.loads(line)
        hz = rec["clock_hz"]
        # P5 = UART (idle 1), P4 = GPIO stimulus (idle 0)
        e5, r5 = reconstruct_runs(rec["entries"], hz, 5, 1)
        e4, r4 = reconstruct_runs(rec["entries"], hz, 4, 0)
        if e5 and not e4:
            pred = decode_uart(e5, r5) or {"family": "unknown", "edges": len(e5)}
        else:
            pred = decode_gpio(e4, r4)
        pred["id"] = rec["id"]
        preds.append(pred)

    out_p.write_text("\n".join(json.dumps(p) for p in preds) + "\n")
    sha = hashlib.sha256(out_p.read_bytes()).hexdigest()
    (out_p.parent / "predictions_sealed.sha256").write_text(f"{sha}  {out_p.name}\n")
    print(f"wrote {out_p} ({len(preds)} predictions), SHA-256: {sha}")


if __name__ == "__main__":
    main()
