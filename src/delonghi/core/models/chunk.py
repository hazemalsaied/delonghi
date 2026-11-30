"""Chunks (P12)."""

from __future__ import annotations

from pydantic import Field as PydanticField

from delonghi.core.models.base import LanguageCode, PersistedModel, Sha256, Slug
from delonghi.core.models.enums import RightsLevel


class Chunk(PersistedModel):
    """A chunk, stored one per line in JSONL (P12-04, P12-05)."""

    id: str
    slug: Slug
    version: int = PydanticField(ge=1)
    node_id: str
    node_path: list[str] = PydanticField(description="Titles from the root to the node.")
    unit_id: str | None = None
    page_start: int = PydanticField(ge=1)
    page_end: int = PydanticField(ge=1)
    char_start: int = PydanticField(ge=0)
    char_end: int = PydanticField(ge=0)
    tokens: int = PydanticField(ge=0)
    language: LanguageCode
    text: str
    text_with_titles: str
    text_hash: Sha256 = PydanticField(description="SHA-256 of the normalised raw text.")
    rights_level: RightsLevel
    oversized: bool = PydanticField(default=False, description="Table longer than the max size.")
