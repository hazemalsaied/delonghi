"""Summary plan (P8) and summaries (P9)."""

from __future__ import annotations

from pydantic import Field as PydanticField

from delonghi.core.models.base import CoreModel, LanguageCode
from delonghi.core.models.enums import SummaryLevel, SummaryStrategy, UnitKind
from delonghi.core.models.provenance import GeneratedBy, Provenance, RequiresGeneratedByMixin


class SummaryUnit(CoreModel):
    """A unit of the summary plan (P8-03)."""

    id: str
    kind: UnitKind
    title: str
    nodes: list[str] = PydanticField(description="Ids of the covered structure nodes.")
    tokens: int = PydanticField(ge=0)
    rationale: str
    parent_unit: str | None = None


class SummaryPlan(RequiresGeneratedByMixin):
    """Summary plan proposed by a model or edited by a user (P8)."""

    strategy: SummaryStrategy
    rationale: str
    units: list[SummaryUnit] = PydanticField(default_factory=list)
    levels: list[SummaryLevel] = PydanticField(default_factory=list)
    source: Provenance

    @property
    def provenance(self) -> Provenance:
        return self.source


class Summary(CoreModel):
    """A generated summary (P9-05). Always labelled with its generator (GEN-17)."""

    id: str
    target_id: str = PydanticField(description="Unit id or level id.")
    level: SummaryLevel
    language: LanguageCode
    text: str
    generated_by: GeneratedBy
