"""`MetadataSource` port: external bibliographic metadata (ARCH-25)."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from pydantic import Field as PydanticField
from pydantic import JsonValue

from delonghi.core.models.base import CoreModel


class MetadataQuery(CoreModel):
    isbn: str | None = None
    title: str | None = None
    authors: list[str] = PydanticField(default_factory=list)
    language: str | None = None


class ExternalRecord(CoreModel):
    source: str
    title: str | None = None
    subtitle: str | None = None
    authors: list[str] = PydanticField(default_factory=list)
    publisher: str | None = None
    year: int | None = None
    isbn: list[str] = PydanticField(default_factory=list)
    language: str | None = None
    raw: dict[str, JsonValue] = PydanticField(default_factory=dict)


@runtime_checkable
class MetadataSource(Protocol):
    @property
    def name(self) -> str:
        """Source identifier, e.g. `openlibrary` (used in `external:{name}`, P3-07)."""
        ...

    def lookup(self, query: MetadataQuery) -> list[ExternalRecord]: ...

    def cover_image(self, isbn: str) -> bytes | None:
        """Cover image for an ISBN (OpenLibrary Covers, P2-04), or `None`."""
        ...
