"""P0 diagnosis: `00_ingest/diagnosis.json` (P0-03 to P0-07)."""

from __future__ import annotations

from pydantic import Field as PydanticField

from delonghi.core.models.base import CoreModel, LanguageCode, PersistedModel, Sha256, Slug
from delonghi.core.models.enums import DocType


class PageDiagnosis(CoreModel):
    """One page (P0-03). A text layer is usable from 20 alphanumeric characters."""

    index: int = PydanticField(ge=1)
    width: float = PydanticField(ge=0)
    height: float = PydanticField(ge=0)
    char_count: int = PydanticField(ge=0, description="Non-whitespace characters.")
    alnum_count: int = PydanticField(ge=0)
    has_text_layer: bool


class Bookmark(CoreModel):
    """A PDF outline entry (P0-04)."""

    title: str
    level: int = PydanticField(ge=1)
    page: int | None = PydanticField(default=None, ge=1)


class Diagnosis(PersistedModel):
    slug: Slug
    sha256: Sha256
    original_filename: str
    file_size: int = PydanticField(ge=0)
    page_count: int = PydanticField(ge=1)
    pages: list[PageDiagnosis]
    text_page_ratio: float = PydanticField(ge=0.0, le=1.0)
    doc_type: DocType
    main_language: LanguageCode = PydanticField(description="fra, eng, ara or und (P0-05).")
    language_sample_pages: list[int] = PydanticField(default_factory=list)
    bookmarks: list[Bookmark] = PydanticField(default_factory=list)
    info: dict[str, str] = PydanticField(default_factory=dict)
    xmp_present: bool = False
    xmp_title: str | None = None
    xmp: dict[str, list[str]] = PydanticField(
        default_factory=dict, description="Dublin Core fields of the document XMP (P0-04)."
    )
