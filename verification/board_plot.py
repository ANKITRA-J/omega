"""Deterministic pi3 baud plot. One mark per distinct requested rate and panel."""
import math


def chart(rates):
    ink, dim, teal, rust = "#132b42", "#445d73", "#00796b", "#ac391d"
    parts = ['<svg xmlns="http://www.w3.org/2000/svg" width="1120" height="472" '
             'viewBox="0 0 1120 472" role="img" aria-labelledby="title desc">',
             '<title id="title">Arty A7-35T UART acceptance at 25 MHz</title>',
             '<desc id="desc">Requested rates passed through 520000 baud. The first rejection '
             'was 525000 baud. The calculated bound is 25000000 divided by 48.</desc>',
             '<rect width="1120" height="472" fill="white"/>',
             '<g font-family="Arial, Helvetica, sans-serif">']
    add = parts.append

    def label(x, y, text, size=17, color=dim, anchor="start", weight=400):
        add(f'<text x="{x:.2f}" y="{y}" font-size="{size}" font-weight="{weight}" '
            f'text-anchor="{anchor}" fill="{color}">{text}</text>')

    def line(x1, y1, x2, y2, color="#d6e0e7", dash="none"):
        add(f'<path d="M{x1:.2f} {y1}L{x2:.2f} {y2}" stroke="{color}" '
            f'stroke-width="1.5" stroke-dasharray="{dash}"/>')

    def panel(lo, hi, y, ticks, log=False):
        def x(rate):
            fraction = math.log(rate / lo) / math.log(hi / lo) if log else (rate-lo)/(hi-lo)
            return 164 + 896 * fraction

        for rate, text in ticks:
            u = x(rate)
            line(u, y-17, u, y+68)
            label(u, y+96, text, anchor="middle")
        for offset, color, text in ((0, teal, "Pass"), (48, rust, "Rejected")):
            line(150, y+offset, 1074, y+offset)
            label(126, y+offset+6, text, 18, color, "end", 700)
        bound = x(25e6/48)
        line(bound, y-26, bound, y+68, ink, "5 4")
        if not log:
            label(bound, y-37, "520,833 nominal", 17, ink, "middle", 700)
        for rate, good in sorted(rates.items()):
            if not lo <= rate <= hi:
                continue
            u = x(rate)
            r = 3 if log else 7
            if good:
                add(f'<circle cx="{u:.2f}" cy="{y}" r="{r}" fill="{teal}"/>')
            else:
                add(f'<path d="M{u:.2f} {y+48-r}l{r} {r} -{r} {r} -{r} -{r}Z" fill="{rust}"/>')

    label(38, 43, "UART burst acceptance", 28, ink, weight=700)
    label(1072, 42, "Arty A7-35T   /   pi3   /   25 MHz", 18, anchor="end")
    label(38, 82, "A    Full sweep", 19, ink, weight=700)
    label(1072, 82, "Requested baud, logarithmic scale", anchor="end")
    panel(4800, 3000000, 121, [(4800, "4.8k"), (9600, "9.6k"), (19200, "19.2k"),
                               (38400, "38.4k"), (115200, "115.2k"), (230400, "230.4k"),
                               (500000, "500k"), (1000000, "1M"), (3000000, "3M")], True)
    line(38, 241, 1082, 241)
    label(38, 281, "B    Transition region", 19, ink, weight=700)
    label(1072, 281, "Requested baud, linear scale", anchor="end")
    panel(500000, 550000, 322, [(v*1000, f"{v}k") for v in range(500, 551, 5)])
    label(38, 454, "Each mark represents one tested rate. The dashed line marks the 48-clock minimum bit period.", 17)
    return "\n".join(parts + ["</g>", "</svg>", ""])


if __name__ == "__main__":
    from board_audit import bursts
    print(chart(bursts()), end="")
