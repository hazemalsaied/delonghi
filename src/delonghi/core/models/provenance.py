"""Provenance of produced values (GEN-14, GEN-15, GEN-17)."""

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Self

from pydantic import AwareDatetime, JsonValue, StringConstraints, model_validator
from pydantic import Field as PydanticField

from delonghi.core.models.base import CoreModel, NonEmptyStr


class Provenance(StrEnum):
    """Origin of a value (GEN-14)."""

    EXTRACTED = "extracted"
    EXTERNAL = "external"
    GENERATED = "generated"
    MANUAL = "manual"


SOURCE_PATTERN = r"^(page:[1-9][0-9]*|xmp|external:(openlibrary|googlebooks)|generated|manual)$"

Source = Annotated[str, StringConstraints(pattern=SOURCE_PATTERN)]
"""Detailed source of a field value (P3-07), plus `generated` for model output (P10-04).

`page:{n}` and `xmp` are extracted from the document, `external:*` come from a
bibliographic service, `generated` from a model and `manual` from a user.
"""

Confidence = Annotated[float, PydanticField(ge=0.0, le=1.0)]


def provenance_of(source: str) -> Provenance:
    """Map a detailed source (P3-07) to its provenance (GEN-14)."""
    if source == "manual":
        return Provenance.MANUAL
    if source == "generated":
        return Provenance.GENERATED
    if source.startswith("external:"):
        return Provenance.EXTERNAL
    return Provenance.EXTRACTED


class GeneratedBy(CoreModel):
    """Label carried by every model-generated content (GEN-17)."""

    provider: NonEmptyStr
    model: NonEmptyStr
    prompt_version: NonEmptyStr


class RequiresGeneratedByMixin(CoreModel):
    """Rejects generated content that lacks its `generated_by` label (GEN-17)."""

    generated_by: GeneratedBy | None = None

    @property
    def provenance(self) -> Provenance:
        raise NotImplementedError  # pragma: no cover - overridden by subclasses

    @model_validator(mode="after")
    def _generated_content_is_labelled(self) -> Self:
        if self.provenance is Provenance.GENERATED and self.generated_by is None:
            raise ValueError("generated content must carry generated_by (GEN-17)")
        return self


class FieldAlternative(CoreModel):
    """A competing value kept aside, e.g. an external value that disagrees (P3-06)."""

    value: JsonValue
    source: Source
    confidence: Confidence | None = None


class Field(RequiresGeneratedByMixin):
    """A metadata value with its provenance (P3-07, GEN-14)."""

    value: JsonValue
    source: Source
    confidence: Confidence | None = None
    confirmed_by: list[Source] = PydanticField(default_factory=list)
    alternatives: list[FieldAlternative] = PydanticField(default_factory=list)
    updated_at: AwareDatetime

    @property
    def provenance(self) -> Provenance:
        return provenance_of(self.source)


def merge_field(existing: Field | None, incoming: Field) -> Field:
    """Merge an incoming value into an existing one.

    A `manual` value is never overwritten by an automatic one (GEN-15); only a
    newer manual value can replace it. Otherwise the incoming value wins.
    """
    if (
        existing is not None
        and existing.provenance is Provenance.MANUAL
        and incoming.provenance is not Provenance.MANUAL
    ):
        return existing
    return incoming
