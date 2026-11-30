"""Step contract (STEP-01, STEP-02).

A step is an independent unit with an id (`P0`…`P13`), a short name, its
dependencies and `run(ctx) -> StepResult`. It reads and writes only through
`ctx.storage`, under the paths given by `ctx.artifact(...)` (STEP-02).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal, Protocol, runtime_checkable

from pydantic import Field as PydanticField

from delonghi.core import paths
from delonghi.core.config import PipelineConfig
from delonghi.core.models import StepStatus
from delonghi.core.models.base import CoreModel
from delonghi.core.ports import Clock, Storage

if TYPE_CHECKING:
    from delonghi.core.container import Ports
    from delonghi.core.prompts import PromptRegistry


class StepResult(CoreModel):
    """Typed result of a step run. `review` waits for human validation (§5.1)."""

    status: Literal[StepStatus.DONE, StepStatus.REVIEW, StepStatus.SKIPPED] = StepStatus.DONE
    artifacts: list[str] = PydanticField(default_factory=list)
    message: str | None = None


@dataclass(frozen=True)
class StepContext:
    """Everything a step may use: document, version, configuration, ports (STEP-01)."""

    slug: str
    version: int
    step_id: str
    config: PipelineConfig
    ports: Ports
    prompts: PromptRegistry | None

    @property
    def storage(self) -> Storage:
        return self.ports.storage

    @property
    def clock(self) -> Clock:
        return self.ports.clock

    def artifact(self, name: str) -> str:
        """Path of a file of the running step."""
        return paths.step_file(self.slug, self.version, self.step_id, name)

    def artifact_of(self, step_id: str, name: str) -> str:
        """Path of a file produced by another step of the same version."""
        return paths.step_file(self.slug, self.version, step_id, name)


@runtime_checkable
class Step(Protocol):
    id: str
    name: str
    depends_on: tuple[str, ...]

    def run(self, ctx: StepContext) -> StepResult: ...
