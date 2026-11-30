"""Base classes and shared constrained types for the data model."""

from __future__ import annotations

from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints

# Version of the persisted data contracts (DATA-02, DATA-03).
# A breaking change increments the major version and moves schemas to `schemas/v{major}/`.
SCHEMA_VERSION = "1.0.0"

LanguageCode = Annotated[str, StringConstraints(pattern=r"^[a-z]{3}$")]
"""ISO 639-3 language code (`fra`, `eng`, `ara`, `und`)."""

StepId = Annotated[str, StringConstraints(pattern=r"^P(1[0-3]|[0-9])$")]
"""Pipeline step identifier, `P0` to `P13`."""

Slug = Annotated[str, StringConstraints(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*-[0-9a-f]{8}$")]
"""Document slug `{base}-{h8}` (NAM-01)."""

Sha256 = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]

NonEmptyStr = Annotated[str, StringConstraints(min_length=1)]


class CoreModel(BaseModel):
    """Base of every data model: unknown fields are rejected."""

    model_config = ConfigDict(extra="forbid")


class PersistedModel(CoreModel):
    """Base of every persisted entity: declares its schema version (DATA-03)."""

    schema_version: str = SCHEMA_VERSION
