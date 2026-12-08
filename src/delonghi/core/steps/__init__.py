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

STEP_DEPENDS_ON: dict[str, tuple[str, ...]] = {
    "P0": (),
    "P1": ("P0",),
    "P2": ("P1",),
    "P3": ("P1",),
    "P4": ("P1", "P3"),
    "P5": ("P0",),
    "P6": ("P4", "P5"),
    "P7": ("P5", "P6"),
    "P8": ("P5", "P7"),
    "P9": ("P3", "P5", "P7", "P8"),
    "P10": ("P3", "P6", "P9"),
    "P11": ("P3", "P6", "P9", "P10"),
    "P12": ("P5", "P7", "P8"),
    "P13": ("P3", "P5", "P6", "P7", "P9", "P10", "P11", "P12"),
}
"""The dependency graph of §5, declared rather than read from the step classes.

Each `Step` declares its own `depends_on`, but reaching them means importing the step
modules — which ARCH-06 forbids the API, since importing a step is holding a reference
to something that can run it. `POST /books/{slug}/steps/{step}/rerun` still has to know
what a rerun invalidates (STEP-09), hence this declaration.

It cannot drift: `tests/unit/steps/test_step_dependencies.py` asserts it is exactly what
the registered steps declare.
"""


def transitive_dependents(step_id: str) -> list[str]:
    """Every step that depends on `step_id`, directly or not, in pipeline order.

    STEP-09: what a rerun of `step_id` invalidates. `P2` (the cover) has no dependents
    at all — nothing is built on it — so rerunning it invalidates nothing, while
    rerunning `P6` invalidates everything from `P7` on.
    """
    found: set[str] = set()
    pending = [step_id]
    while pending:
        current = pending.pop()
        for candidate, dependencies in STEP_DEPENDS_ON.items():
            if current in dependencies and candidate not in found:
                found.add(candidate)
                pending.append(candidate)
    return sorted(found, key=lambda step: int(step[1:]))


__all__ = [
    "MODEL_STEPS",
    "REGISTRY",
    "SEQUENCE_A",
    "SEQUENCE_B",
    "STEP_DEPENDS_ON",
    "Step",
    "StepContext",
    "StepResult",
    "transitive_dependents",
]
