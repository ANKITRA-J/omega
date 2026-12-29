"""Choose routing reserves for placement, sizing and final guide generation."""
from decimal import Decimal

from librelane.config import Variable
from librelane.steps import Step
from librelane.steps.openroad import GlobalPlacement, GlobalRouting


@Step.factory.register()
class OmegaPlacement(GlobalPlacement):
    id = "Project.OmegaPlacement"
    name = "Omega global placement"

    def __init__(self, config, state_in, **kwargs):
        # The placer spreads cells with a uniform reserve. Global routing
        # can use more tracks on Metal3, the only horizontal signal layer.
        reserve = config["GRT_ADJUSTMENT"]
        kwargs["GRT_LAYER_ADJUSTMENTS"] = [reserve] * 4 + [0]
        super().__init__(config, state_in, **kwargs)


class FinalReserve:
    """Use the project guide reserve when a step reroutes the sized design."""

    def __init__(self, config, state_in, **kwargs):
        adjustments = list(config["GRT_LAYER_ADJUSTMENTS"])
        adjustments[2] = config["FINAL_METAL3_ADJUSTMENT"]
        kwargs["GRT_LAYER_ADJUSTMENTS"] = adjustments
        super().__init__(config, state_in, **kwargs)


@Step.factory.register()
class FinalGuides(FinalReserve, GlobalRouting):
    """Regenerate guides for the sized netlist without modifying the cells."""

    id = "Project.FinalGuides"
    name = "Omega final routing guides"
    config_vars = GlobalRouting.config_vars + [
        Variable("FINAL_METAL3_ADJUSTMENT", Decimal,
                 "Metal3 track reserve for the final set of routing guides.")
    ]


def _fmt_um(value):
    text = f"{value:.6f}".rstrip("0").rstrip(".")
    return "0" if text in ("", "-0") else text


def cut_supply_gap_obs(lef_text, layer="Metal4", gap_tol=0.5):
    """Trim only split-power column gaps from OBS rectangles on one layer.

    IHP SRAM LEFs place OBS rectangles across the spacing gap between vertical
    VDD! and VDDARRAY! pin segments on the same column (e.g. y 39.085-45.205),
    even though the macro GDS has no Metal4 drawing, pin, or Via3 there.
    Cutting only those power-column spans lets OpenROAD.IRDropReport evaluate
    VPWR without editing the PDK, any PIN section, or any other layer.
    """
    import re

    rect_re = re.compile(r"^(\s*RECT\s+)(\S+)\s+(\S+)\s+(\S+)\s+(\S+)(\s*;.*)$")
    lines = lef_text.splitlines(keepends=True)

    # Collect horizontal spans of vertical Metal4 rects on power pins.
    power_rects = {}  # (x1_key, x2_key) -> list of (x1, x2, y1, y2)
    in_pin = False
    is_power = False
    cur_layer = None
    pin_buf = []
    for line in lines:
        toks = line.split()
        if not toks:
            continue
        head = toks[0]
        if head == "PIN" and len(toks) >= 2:
            in_pin = True
            is_power = False
            cur_layer = None
            pin_buf = []
        elif in_pin and head == "USE" and len(toks) >= 2 and toks[1].rstrip(";") == "POWER":
            is_power = True
        elif in_pin and head == "LAYER" and len(toks) >= 2:
            cur_layer = toks[1].rstrip(";")
        elif in_pin and head == "RECT" and cur_layer == layer:
            m = rect_re.match(line)
            if m:
                pin_buf.append(tuple(float(m.group(i)) for i in range(2, 6)))
        elif in_pin and head == "END" and len(toks) >= 2:
            if is_power:
                for x1, y1, x2, y2 in pin_buf:
                    key = (round(x1, 4), round(x2, 4))
                    power_rects.setdefault(key, []).append((x1, x2, y1, y2))
            in_pin = False
            cur_layer = None
            pin_buf = []

    def bridged_spans(ox1, oy1, ox2, oy2):
        spans = []
        for rects in power_rects.values():
            px1 = rects[0][0]
            px2 = rects[0][1]
            if px2 <= ox1 + 1e-6 or px1 >= ox2 - 1e-6:
                continue
            has_below = any(oy1 - gap_tol <= y2 <= oy1 + 1e-4 for _, _, _, y2 in rects)
            has_above = any(oy2 - 1e-4 <= y1 <= oy2 + gap_tol for _, _, y1, _ in rects)
            if has_below and has_above:
                spans.append((max(ox1, px1), min(ox2, px2)))
        if not spans:
            return []
        spans.sort()
        merged = [spans[0]]
        for a, b in spans[1:]:
            if a <= merged[-1][1] + 1e-6:
                merged[-1] = (merged[-1][0], max(merged[-1][1], b))
            else:
                merged.append((a, b))
        return merged

    out = []
    in_obs = False
    cur_layer = None
    cuts = 0
    cut_area = 0.0
    for line in lines:
        toks = line.split()
        head = toks[0] if toks else ""
        if head == "OBS":
            in_obs = True
            cur_layer = None
            out.append(line)
            continue
        if in_obs and head == "END":
            in_obs = False
            cur_layer = None
            out.append(line)
            continue
        if in_obs and head == "LAYER" and len(toks) >= 2:
            cur_layer = toks[1].rstrip(";")
            out.append(line)
            continue
        if in_obs and cur_layer == layer and head == "RECT":
            m = rect_re.match(line)
            if m:
                prefix, sx1, sy1, sx2, sy2, _ = m.groups()
                suffix = line[m.end(5):]
                ox1, oy1, ox2, oy2 = map(float, (sx1, sy1, sx2, sy2))
                spans = bridged_spans(ox1, oy1, ox2, oy2)
                if spans:
                    cursor = ox1
                    pieces = []
                    for a, b in spans:
                        if a - cursor > 1e-6:
                            pieces.append((cursor, a))
                        cut_area += (b - a) * (oy2 - oy1)
                        cuts += 1
                        cursor = b
                    if ox2 - cursor > 1e-6:
                        pieces.append((cursor, ox2))
                    for a, b in pieces:
                        out.append(f"{prefix}{_fmt_um(a)} {sy1} {_fmt_um(b)} {sy2}{suffix}")
                    continue
        out.append(line)
    return "".join(out), cuts, cut_area


def activate_ci_profile():
    """Apply CI routing reserves and scoped supply-gap LEF trims in Actions.

    The action selects Classic by name. Preserve its step order, IDs, enable
    flags and checks, then let LibreLane apply src/config.json as usual.
    """
    import dataclasses
    from pathlib import Path

    from librelane.flows import Flow
    from librelane.flows.classic import Classic
    from librelane.logging import info
    from librelane.steps.openroad import RepairDesignPostGRT, ResizerTimingPostGRT

    class DesignRepair(FinalReserve, RepairDesignPostGRT):
        pass

    class TimingRepair(FinalReserve, ResizerTimingPostGRT):
        pass

    Base = Classic.Substitute({
        RepairDesignPostGRT.id: DesignRepair,
        ResizerTimingPostGRT.id: TimingRepair,
    })

    @Flow.factory.register("Classic")
    class OmegaCIFlow(Base):
        def run(self, initial_state, **kwargs):
            macros = dict(self.config["MACROS"] or {})
            layer = self.config.get("EXTEND_STRIPES_LAYER") or "Metal4"
            out_dir = Path(self.run_dir) / "ci_lef"
            updated = False
            for name, macro in list(macros.items()):
                new_lefs = []
                macro_changed = False
                for lef in macro.lef:
                    src = Path(str(lef))
                    raw = src.read_text()
                    trimmed, cuts, area = cut_supply_gap_obs(raw, layer=layer)
                    if not cuts:
                        new_lefs.append(lef)
                        continue
                    out_dir.mkdir(parents=True, exist_ok=True)
                    dst = out_dir / src.name
                    dst.write_text(trimmed)
                    info(f"[CI] {name}: trimmed {cuts} split-power {layer} OBS gap(s) "
                         f"({area:.4f} um^2) in {dst}")
                    new_lefs.append(dst)
                    macro_changed = True
                if macro_changed:
                    macros[name] = dataclasses.replace(macro, lef=new_lefs)
                    updated = True
            if updated:
                self.config = self.config.copy(MACROS=macros)
                resolved = getattr(self, "config_resolved_path", None)
                if resolved:
                    Path(resolved).write_text(self.config.dumps())
            return super().run(initial_state, **kwargs)
