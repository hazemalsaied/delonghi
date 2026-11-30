"""Pipeline steps. Each real step registers itself in `REGISTRY` in its own ticket."""

from delonghi.core.steps.base import Step, StepContext, StepResult

SEQUENCE_A: tuple[str, ...] = tuple(f"P{i}" for i in range(9))
"""Analysis: P0 to P8 (SEQ-01)."""
SEQUENCE_B: tuple[str, ...] = tuple(f"P{i}" for i in range(9, 14))
"""Generation: P9 to P13 (SEQ-01)."""

MODEL_STEPS: frozenset[str] = frozenset({"P1", "P3", "P4", "P5", "P8", "P9", "P10", "P11"})
"""Steps that may call a model (§5.2, « Appelle un modèle »): subject to cost quotas (USE-06)."""

REGISTRY: dict[str, Step] = {}
"""Steps of the pipeline by id (`P0`…`P13`)."""

__all__ = [
    "MODEL_STEPS",
    "REGISTRY",
    "SEQUENCE_A",
    "SEQUENCE_B",
    "Step",
    "StepContext",
    "StepResult",
]
