"""Timing and electrical repair for the Omega physical build."""
from pathlib import Path

from librelane.steps import Step
from librelane.steps.openroad import (CheckAntennas, RepairAntennasPostGRT,
                                      RepairDesignPostGRT, ResizerTimingPostGRT)
from librelane.steps.step import CompositeStep


@Step.factory.register()
class Closure(RepairDesignPostGRT):
    id = "Project.Closure"
    name = "Omega incremental timing and load repair"

    def get_script_path(self):
        return str(Path(__file__).parent / "src" / "close.tcl")


@Step.factory.register()
class Incremental(RepairDesignPostGRT):
    id = "Project.Incremental"
    name = "Omega final load and antenna repair"

    def get_script_path(self):
        return str(Path(__file__).parent / "src" / "incremental.tcl")

# Use the normal LibreLane validation for all per-step overrides. The clock,
# derates and routing layer limits are identical to the surrounding flow.
class _Margin(ResizerTimingPostGRT):
    def __init__(self, config, state):
        super().__init__(config, state, GRT_RESIZER_SETUP_BUFFER_REMOVAL=False,
                         GRT_RESIZER_SETUP_SLACK_MARGIN=0.85, GRT_RESIZER_HOLD_SLACK_MARGIN=0.135)


class _Electrical(RepairDesignPostGRT):
    def __init__(self, config, state):
        super().__init__(config, state, MAX_FANOUT_CONSTRAINT=8,
                         GRT_DESIGN_REPAIR_MAX_SLEW_PCT=15, GRT_DESIGN_REPAIR_MAX_CAP_PCT=12)


class _Protect(RepairAntennasPostGRT):
    def __init__(self, config, state):
        super().__init__(config, state, MAX_FANOUT_CONSTRAINT=8)


class _Timing(Closure):
    def __init__(self, config, state):
        super().__init__(config, state, MAX_FANOUT_CONSTRAINT=8)


class _Loads(Incremental):
    def __init__(self, config, state):
        super().__init__(config, state, MAX_FANOUT_CONSTRAINT=8)


@Step.factory.register()
class OptimizeOmega(CompositeStep):
    id = "Project.OptimizeOmega"
    name = "Repair Omega timing, guard loads and antenna violations"
    Steps = [_Margin, _Electrical, _Protect, _Timing, RepairAntennasPostGRT, _Loads, CheckAntennas]
