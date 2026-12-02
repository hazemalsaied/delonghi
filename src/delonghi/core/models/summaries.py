"""Summary plan (P8) and summaries (P9)."""

from __future__ import annotations

from pydantic import Field as PydanticField

from delonghi.core.models.base import CoreModel, LanguageCode, PersistedModel, Slug
from delonghi.core.models.enums import SummaryLevel, SummaryStrategy, UnitKind
from delonghi.core.models.provenance import GeneratedBy, Provenance, RequiresGeneratedByMixin


class SummaryUnit(CoreModel):
    """A unit of the summary plan (P8-03).

    `nodes` is a single-element list for a `split` unit: the one oversized node being
    split, with `char_start`/`char_end` giving this unit's own sub-range within that
    node's range (`tree.json`), at a paragraph boundary (P8-06) — not part of P8-03's
    required fields, `None` for every other unit kind.
    """

    id: str
    kind: UnitKind
    title: str
    nodes: list[str] = PydanticField(description="Ids of the covered structure nodes.")
    tokens: int = PydanticField(ge=0)
    rationale: str
    parent_unit: str | None = None
    char_start: int | None = PydanticField(default=None, ge=0)
    char_end: int | None = PydanticField(default=None, ge=0)


class SummaryPlan(RequiresGeneratedByMixin):
    """Summary plan proposed by a model or edited by a user (P8)."""

    strategy: SummaryStrategy
    rationale: str
    units: list[SummaryUnit] = PydanticField(default_factory=list)
    levels: list[SummaryLevel] = PydanticField(default_factory=list)
    source: Provenance
    corrected: bool = PydanticField(
        default=False,
        description="The model's plan violated an invariant and was corrected (P8-05).",
    )

    @property
    def provenance(self) -> Provenance:
        return self.source


class SummaryPlanResult(PersistedModel):
    """`08_summary_plan/plan.json`: the summary plan, as persisted (P8)."""

    slug: Slug
    version: int = PydanticField(ge=1)
    plan: SummaryPlan


class UnitDraft(CoreModel):
    """One unit proposed by the `light` model, before invariant checking (P8-02, P8-03)."""

    id: str
    kind: UnitKind
    title: str
    nodes: list[str] = PydanticField(default_factory=list)
    tokens: int = PydanticField(ge=0)
    rationale: str
    parent_unit: str | None = None


class PlanDraft(CoreModel):
    """Output of the summary plan prompt, before invariant checking (P8-02)."""

    strategy: SummaryStrategy
    rationale: str
    units: list[UnitDraft] = PydanticField(default_factory=list)


class Summary(CoreModel):
    """A generated summary (P9-05). Always labelled with its generator (GEN-17)."""

    id: str
    target_id: str = PydanticField(description="Unit id or level id.")
    level: SummaryLevel
    language: LanguageCode
    text: str
    generated_by: GeneratedBy


class SummaryText(CoreModel):
    """Output of the P9 map/reduce/single prompts (P9-05's `text`)."""

    summary: str = PydanticField(min_length=1)


class SummaryResult(PersistedModel):
    """`09_summaries/summaries.json` (P9)."""

    slug: Slug
    version: int = PydanticField(ge=1)
    summaries: list[Summary] = PydanticField(default_factory=list)
