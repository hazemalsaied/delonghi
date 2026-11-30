"""Implicit (thematic) metadata (P10)."""

from __future__ import annotations

from pydantic import Field as PydanticField

from delonghi.core.models.base import CoreModel, LanguageCode
from delonghi.core.models.provenance import Provenance, RequiresGeneratedByMixin


class ImplicitEntity(RequiresGeneratedByMixin):
    """A theme, subject, keyword or named entity (P10-01, P10-03)."""

    name: str = PydanticField(description="Form used in the document.")
    original_form: str | None = None
    original_language: LanguageCode | None = None
    type: str | None = None
    source: Provenance

    @property
    def provenance(self) -> Provenance:
        return self.source


class ImplicitMetadata(CoreModel):
    """Implicit metadata of a document (P10-01)."""

    themes: list[ImplicitEntity] = PydanticField(default_factory=list)
    subjects: list[ImplicitEntity] = PydanticField(default_factory=list)
    disciplines: list[ImplicitEntity] = PydanticField(default_factory=list)
    keywords: list[ImplicitEntity] = PydanticField(default_factory=list)
    periods: list[ImplicitEntity] = PydanticField(default_factory=list)
    places: list[ImplicitEntity] = PydanticField(default_factory=list)
    persons: list[ImplicitEntity] = PydanticField(default_factory=list)
    organizations: list[ImplicitEntity] = PydanticField(default_factory=list)
    works: list[ImplicitEntity] = PydanticField(default_factory=list)
