"""Pipeline steps. Each real step registers itself in `REGISTRY` in its own ticket."""

from delonghi.core.steps.base import Step, StepContext, StepResult

REGISTRY: dict[str, Step] = {}
"""Steps of the pipeline by id (`P0`…`P13`)."""

__all__ = ["REGISTRY", "Step", "StepContext", "StepResult"]
