"""Keep the conservative routing budget during placement of the four lanes."""
from librelane.steps import Step
from librelane.steps.openroad import GlobalPlacement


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
