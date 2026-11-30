"""Translations for indexing and translation profiles (P11)."""

from __future__ import annotations

from pydantic import Field as PydanticField

from delonghi.core.models.base import CoreModel, LanguageCode, PersistedModel
from delonghi.core.models.enums import TranslationTargetType
from delonghi.core.models.provenance import GeneratedBy


class TranslationIssue(CoreModel):
    """A deviation found after translation: glossary or original form (P11-06)."""

    code: str
    detail: str


class Translation(CoreModel):
    """A translated element, referencing its source (P11-08)."""

    id: str
    target_type: TranslationTargetType
    target_id: str
    source_lang: LanguageCode
    target_lang: LanguageCode
    text: str
    profile_id: str
    issues: list[TranslationIssue] = PydanticField(default_factory=list)
    generated_by: GeneratedBy


class GlossaryEntry(CoreModel):
    source_term: str
    source_lang: LanguageCode
    target_term: str
    target_lang: LanguageCode
    note: str | None = None


class TranslationProfile(PersistedModel):
    """Translation profile (P11-04)."""

    id: str
    name: str
    owner: str
    shared: bool = False
    instructions: str = ""
    glossary: list[GlossaryEntry] = PydanticField(default_factory=list)
    model: str
