"""Explicit metadata (P3): model output and `03_metadata/explicit.json`."""

from __future__ import annotations

from pydantic import Field as PydanticField

from delonghi.core.models.base import CoreModel, PersistedModel, Slug
from delonghi.core.models.provenance import Field

TEXT_FIELDS = (
    "title",
    "subtitle",
    "publisher",
    "publication_place",
    "edition",
    "series",
    "original_title",
)
YEAR_FIELDS = ("publication_year", "original_publication_year")
LIST_FIELDS = ("authors", "translators", "editors")
LANGUAGE_FIELDS = ("language", "original_language")
FIELDS = (*TEXT_FIELDS, *YEAR_FIELDS, *LIST_FIELDS, "isbn", *LANGUAGE_FIELDS)
"""P3-01 fields stored as `Field` (`page_count` stays on the `Book`, from P0)."""


class LocatedText(CoreModel):
    value: str = PydanticField(min_length=1)
    page: int = PydanticField(ge=1)


class LocatedYear(CoreModel):
    value: int = PydanticField(ge=1, le=2100)
    page: int = PydanticField(ge=1)


class ExtractedMetadata(CoreModel):
    """Output of the `light` model over the title and metadata pages (P3-02)."""

    title: LocatedText | None = None
    subtitle: LocatedText | None = None
    authors: list[LocatedText] = PydanticField(default_factory=list)
    translators: list[LocatedText] = PydanticField(default_factory=list)
    editors: list[LocatedText] = PydanticField(default_factory=list)
    publisher: LocatedText | None = None
    publication_place: LocatedText | None = None
    publication_year: LocatedYear | None = None
    edition: LocatedText | None = None
    isbn: list[LocatedText] = PydanticField(default_factory=list)
    series: LocatedText | None = None
    language: str | None = None
    original_title: LocatedText | None = None
    original_language: str | None = None
    original_publication_year: LocatedYear | None = None


class ExplicitMetadata(PersistedModel):
    """`03_metadata/explicit.json` (P3-01, P3-07)."""

    slug: Slug
    version: int = PydanticField(ge=1)
    fields: dict[str, Field] = PydanticField(default_factory=dict)
    source_pages: list[int] = PydanticField(default_factory=list)
    queried: list[str] = PydanticField(
        default_factory=list, description="External sources queried."
    )
