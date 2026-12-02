"""Translation profiles (P11-04), loaded from `config/translation_profiles/{id}.yaml`.

A profile is repo-committed, non-document configuration, outside `ctx.storage`'s
artifact tree — the same kind of exception already made for `prompts/*.v{n}.md`
(`PromptRegistry.from_repository`, STEP-04) and `config/pricing.yaml`
(`delonghi.core.pricing.load_pricing`). `yaml` is a pure-utility dependency allowed
directly in the core (ADR-022).

A profile's glossary can be exported to, and re-imported from, CSV so a human can
edit it in a spreadsheet (P11-04).
"""

from __future__ import annotations

import csv
import io
from collections.abc import Sequence
from pathlib import Path

import yaml
from pydantic import ValidationError

from delonghi.core.errors import ConfigError
from delonghi.core.models.translation import GlossaryEntry, TranslationProfile

REPOSITORY_PROFILES = Path(__file__).resolve().parents[4] / "config" / "translation_profiles"

GLOSSARY_CSV_FIELDS = ("source_term", "source_lang", "target_term", "target_lang", "note")


def load_profile(profile_id: str, *, root: Path = REPOSITORY_PROFILES) -> TranslationProfile:
    path = root / f"{profile_id}.yaml"
    try:
        profile = TranslationProfile.model_validate(
            yaml.safe_load(path.read_text(encoding="utf-8"))
        )
    except (OSError, yaml.YAMLError, ValidationError) as exc:
        raise ConfigError(f"invalid translation profile {profile_id!r} ({path}): {exc}") from exc
    if profile.id != profile_id:
        raise ConfigError(f"{path}: profile id {profile.id!r} does not match {profile_id!r}")
    return profile


def glossary_to_csv(entries: Sequence[GlossaryEntry]) -> str:
    """P11-04: export a glossary for editing in a spreadsheet."""
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=GLOSSARY_CSV_FIELDS)
    writer.writeheader()
    for entry in entries:
        writer.writerow({field: getattr(entry, field) or "" for field in GLOSSARY_CSV_FIELDS})
    return buffer.getvalue()


def glossary_from_csv(text: str) -> list[GlossaryEntry]:
    """P11-04: import a glossary edited in a spreadsheet."""
    reader = csv.DictReader(io.StringIO(text))
    return [
        GlossaryEntry(
            source_term=row["source_term"],
            source_lang=row["source_lang"],
            target_term=row["target_term"],
            target_lang=row["target_lang"],
            note=row.get("note") or None,
        )
        for row in reader
    ]
