"""Table of contents (P4, P6)."""

from __future__ import annotations

from typing import Literal

from pydantic import Field as PydanticField

from delonghi.core.models.base import CoreModel, PersistedModel
from delonghi.core.models.enums import NodeKind, NumberingSystem, TocEntryStatus
from delonghi.core.models.provenance import Provenance, RequiresGeneratedByMixin


class TocEntry(RequiresGeneratedByMixin):
    """A table of contents entry, drafted by P4 and verified by P6."""

    id: str
    title: str
    level: int = PydanticField(ge=1, description="1 is the highest level (P4-06).")
    kind: NodeKind | None = PydanticField(default=None, description="Suggested node kind.")
    declared_page_raw: str | None = PydanticField(default=None, description="Page as printed.")
    declared_page_system: NumberingSystem = NumberingSystem.NONE
    declared_page_value: int | None = None
    pdf_page: int | None = PydanticField(default=None, ge=1)
    status: TocEntryStatus | None = PydanticField(default=None, description="Set by P6.")
    match_score: float | None = PydanticField(default=None, ge=0.0, le=100.0)
    matched_text: str | None = None
    source: Provenance

    @property
    def provenance(self) -> Provenance:
        return self.source


class OffsetSegment(CoreModel):
    """A run of PDF pages sharing a constant offset `pdf_page - declared_page_value` (P6-04)."""

    system: NumberingSystem
    from_pdf_page: int = PydanticField(ge=1)
    to_pdf_page: int = PydanticField(ge=1)
    offset: int


class VerifiedToc(PersistedModel):
    """Content of `06_toc/verified.json`: the verified TOC (P6), possibly edited in review (SEQ-06)."""

    entries: list[TocEntry] = PydanticField(default_factory=list)


class DraftEntry(CoreModel):
    """One entry read by the `light` model on the TOC pages (P4-06)."""

    title: str = PydanticField(min_length=1)
    level: int = PydanticField(ge=1)
    declared_page_raw: str | None = None
    kind: NodeKind | None = None


class TocDraft(CoreModel):
    """Output of the textual (and visual) TOC prompts."""

    entries: list[DraftEntry] = PydanticField(default_factory=list)


class TocDraftResult(PersistedModel):
    """`04_toc/draft.json` (P4-01 to P4-08)."""

    slug: str
    version: int = PydanticField(ge=1)
    strategy: Literal["bookmarks", "textual", "visual", "none"]
    score: float | None = PydanticField(default=None, ge=0.0, le=1.0)
    candidate_scores: dict[str, float] = PydanticField(default_factory=dict)
    toc_pages: list[int] = PydanticField(default_factory=list)
    status: Literal["ok", "review"] = "ok"
    reason: Literal["TOC_NOT_FOUND"] | None = None  # P4-08
    entries: list[TocEntry] = PydanticField(default_factory=list)
