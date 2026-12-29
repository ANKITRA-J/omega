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


def activate_ci_profile():
    """Use the final Metal3 reserve for both reroutes in the action checkout.

    The action selects Classic by name. Preserve its step order, IDs, enable
    flags and checks, then let LibreLane apply src/config.json as usual.
    """
    from librelane.flows import Flow
    from librelane.flows.classic import Classic
    from librelane.steps.openroad import RepairDesignPostGRT, ResizerTimingPostGRT

    class DesignRepair(FinalReserve, RepairDesignPostGRT):
        pass

    class TimingRepair(FinalReserve, ResizerTimingPostGRT):
        pass

    Flow.factory.register("Classic")(Classic.Substitute({
        RepairDesignPostGRT.id: DesignRepair,
        ResizerTimingPostGRT.id: TimingRepair,
    }))
