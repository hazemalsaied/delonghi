"""Book entity and its cover and validation records (§14.2)."""

from __future__ import annotations

from pydantic import AwareDatetime
from pydantic import Field as PydanticField

from delonghi.core.models.base import CoreModel, LanguageCode, PersistedModel, Sha256, Slug
from delonghi.core.models.enums import (
    CoverOperation,
    DocType,
    DocumentKind,
    DocumentState,
    RightsLevel,
)
from delonghi.core.models.provenance import Field, Provenance
from delonghi.core.models.structure import Node
from delonghi.core.models.summaries import Summary, SummaryPlan
from delonghi.core.models.thematic import ImplicitMetadata
from delonghi.core.models.toc import OffsetSegment, TocEntry
from delonghi.core.models.translation import Translation
from delonghi.core.models.usage import UsageSummary


class CropBox(CoreModel):
    """Crop rectangle, as fractions of the page width and height."""

    left: float = PydanticField(ge=0.0, le=1.0)
    top: float = PydanticField(ge=0.0, le=1.0)
    right: float = PydanticField(ge=0.0, le=1.0)
    bottom: float = PydanticField(ge=0.0, le=1.0)


class CoverRectification(CoreModel):
    """Manual cover rectification and its parameters (P2-04, P2-05)."""

    operation: CoverOperation
    page: int | None = PydanticField(default=None, ge=1)
    crop: CropBox | None = None
    upload_uri: str | None = None
    isbn: str | None = None


class Cover(CoreModel):
    uri: str
    thumb_uri: str
    source_page: int | None = PydanticField(default=None, ge=1)
    source: Provenance
    rectification: CoverRectification | None = None


class QualityAlert(CoreModel):
    """Quality alert making the review mandatory (SEQ-09)."""

    code: str
    message: str


class Validation(CoreModel):
    """Human validation between sequences A and B (SEQ-05)."""

    validated_by: str | None = None
    validated_at: AwareDatetime | None = None
    changed: list[str] = PydanticField(default_factory=list)
    alerts: list[QualityAlert] = PydanticField(default_factory=list)


class Book(PersistedModel):
    """A document and everything produced for it. Chunks are stored apart (P12-08)."""

    slug: Slug = PydanticField(frozen=True, description="Set at P0, never changed (NAM-05).")
    sha256: Sha256
    original_filename: str = PydanticField(description="Kept verbatim (NAM-06).")
    owner_id: str
    is_demo: bool = False
    rights_level: RightsLevel = RightsLevel.COPYRIGHTED
    current_version: int = PydanticField(default=1, ge=1)
    main_language: LanguageCode | None = None
    languages: list[LanguageCode] = PydanticField(default_factory=list)
    doc_type: DocType | None = None
    document_kind: DocumentKind | None = None
    state: DocumentState = DocumentState.ANALYSIS_PENDING
    validation: Validation = PydanticField(default_factory=Validation)
    page_count: int | None = PydanticField(default=None, ge=0)
    cover: Cover | None = None
    metadata_explicit: dict[str, Field] = PydanticField(default_factory=dict)
    metadata_implicit: ImplicitMetadata | None = None
    toc: list[TocEntry] = PydanticField(default_factory=list)
    page_offsets: list[OffsetSegment] = PydanticField(default_factory=list)
    structure: Node | None = None
    summary_plan: SummaryPlan | None = None
    summaries: list[Summary] = PydanticField(default_factory=list)
    translations: list[Translation] = PydanticField(default_factory=list)
    chunks_uri: str | None = None
    chunk_count: int = PydanticField(default=0, ge=0)
    usage_summary: UsageSummary = PydanticField(default_factory=UsageSummary)
