"""Exercise policy causality and reject alterations of captured outputs in memory."""
import csv
from run import ROOT, IRQ, P2_OE, P5_OE, capture, case, measure, programs


def main():
    out = ROOT / "build/veto6"
    out.mkdir(exist_ok=True, parents=True)
    with (out / "windows.csv").open("w", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["index", "cause", "clock", "from_trigger", "pads", "control", "probe"])
        for i in range(6):
            stim = case(i)
            cause, _, _, _, n, k, pads, onset = stim
            pair, cfg = programs(cause, n, k)
            a, b = [capture(img, cfg, pads, j) for j, img in enumerate(pair)]
            result = measure(stim, a, b)
            assert result[-1] == "PASS", result
            trip = result[0]
            for t in range(onset - 2, trip + 4):
                writer.writerow([i, cause, t, t-onset, f"{pads[t]:02x}",
                                 f"{a[0][t]:06x}", f"{b[0][t]:06x}"])
    # Fresh simulation with the same cause-6 program. Only the policy mask changes.
    unmasked = [(l, p, v & ~(1 << 27) if p == 16 else v) for l, p, v in cfg]
    words, status, crc, _ = capture(pair[1], unmasked, pads, False)
    assert status & ~128 == 0x17 and crc == b[2] and not any(x & IRQ for x in words)
    assert sum(bool(x & P2_OE) for x in words) == 2 and words[trip] & P5_OE
    print("PASS policy mask cleared: no IRQ, P2 low for two clocks, P5 still enabled at former IRQ")
    # The remaining controls intentionally corrupt a copy of the last capture.
    for label, mask, component, expected in [
        ("missing IRQ sample", IRQ, 0, "IRQ waveform"),
        ("one-clock late P5 release", P5_OE, 0, "P5 drive"),
        ("extra P2 low", P2_OE, 0, "P2 drive"),
        ("missing SPI enable", 1 << 8, 0, "healthy pin difference"),
        ("bad CRC", 1, 2, "CRC"),
        ("wrong owner", 1 << 26, 3, "trace cause"),
        ("wrong status", 1 << 16, 1, "status"),
    ]:
        altered = list(b)
        if component == 0:
            altered[0] = list(b[0])
            altered[0][trip] ^= mask
        else:
            altered[component] ^= mask
        check = measure(stim, a, altered)
        assert expected in check[-1], (label, check)
        if label == "missing SPI enable":
            assert check[-3:-1] == [1, 1], check
        print(f"REJECT {label}: {check[-1]}")
    print("PASS 7/7 capture corruptions rejected")


if __name__ == "__main__":
    main()
