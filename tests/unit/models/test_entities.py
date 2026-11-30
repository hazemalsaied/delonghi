"""Tests des entités du modèle de données (DATA-01, DATA-03, GEN-17)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest
from pydantic import BaseModel, ValidationError

from delonghi.core import models
from delonghi.core.models import (
    SCHEMA_VERSION,
    Book,
    Chunk,
    Field,
    GeneratedBy,
    ImplicitEntity,
    IngestionJob,
    IngestionRequest,
    Provenance,
    Summary,
    SummaryPlan,
    TocEntry,
    TranslationProfile,
    UsageRecord,
    User,
)
from delonghi.core.models import Translation as TranslationModel

T0 = datetime(2026, 1, 1, tzinfo=UTC)
GEN = {"provider": "deepseek", "model": "deepseek-chat", "prompt_version": "p9_summarize_map.v1"}
SLUG = "de-la-democratie-en-amerique-tome-1-a71c0e94"
SHA = "a71c0e94" + "0" * 56

ENTITIES_14_2 = [
    "Book",
    "Field",
    "TocEntry",
    "OffsetSegment",
    "Node",
    "SummaryPlan",
    "Summary",
    "ImplicitMetadata",
    "Translation",
    "Chunk",
    "IngestionJob",
    "IngestionRequest",
    "TranslationProfile",
    "UsageRecord",
    "User",
]

# Entités persistées : StateStore (DATA-11) et fichiers JSONL de chunks (P12-08).
PERSISTED = [Book, Chunk, IngestionJob, IngestionRequest, TranslationProfile, UsageRecord, User]


def _minimal(model: type[BaseModel]) -> dict[str, Any]:
    payloads: dict[type[BaseModel], dict[str, Any]] = {
        Book: {
            "slug": SLUG,
            "sha256": SHA,
            "original_filename": "De la démocratie en Amérique (Tome 1).pdf",
            "owner_id": "u1",
        },
        Chunk: {
            "id": "c1",
            "slug": SLUG,
            "version": 1,
            "node_id": f"{SLUG}/n01",
            "node_path": ["Introduction"],
            "unit_id": "u01",
            "page_start": 1,
            "page_end": 2,
            "char_start": 0,
            "char_end": 100,
            "tokens": 25,
            "language": "fra",
            "text": "Texte.",
            "text_with_titles": "Introduction > Texte.",
            "text_hash": "0" * 64,
            "rights_level": "public_domain",
        },
        IngestionJob: {
            "id": "j1",
            "slug": SLUG,
            "version": 1,
            "user_id": "u1",
            "mode": "oneshot",
            "llm_schedule": "now",
            "review_gate": "required",
            "status": "pending",
            "sequence": "A",
            "created_at": T0,
        },
        IngestionRequest: {
            "id": "r1",
            "user_id": "u1",
            "upload_uri": "gs://bucket/uploads/r1.pdf",
            "rights_declaration": {"text": "Domaine public.", "declared_at": T0},
            "status": "pending",
        },
        TranslationProfile: {
            "id": "p1",
            "name": "Défaut",
            "owner": "u1",
            "shared": False,
            "instructions": "",
            "model": "deepseek-chat",
        },
        UsageRecord: {
            "slug": SLUG,
            "version": 1,
            "step": "P9",
            "provider": "deepseek",
            "model": "deepseek-chat",
            "input_tokens": 1000,
            "cached_input_tokens": 0,
            "output_tokens": 200,
            "pricing_window": "off_peak",
            "unit_prices": {"input": 0.27, "cached_input": 0.07, "output": 1.1},
            "cost_usd": 0.0005,
            "latency_ms": 1200,
            "prompt_version": "p9_summarize_map.v1",
            "status": "ok",
            "timestamp": T0,
        },
        User: {
            "id": "u1",
            "email": "someone@example.org",
            "display_name": "Someone",
            "role": "tester",
            "created_at": T0,
        },
    }
    return payloads[model]


# --- DATA-01 -----------------------------------------------------------------


@pytest.mark.parametrize("name", ENTITIES_14_2)
def test_entities_are_pydantic_models_in_core_models(name: str) -> None:
    """Vérifie DATA-01 : chaque entité du §14.2 est un modèle Pydantic de `delonghi.core.models`."""
    entity = getattr(models, name)

    assert issubclass(entity, BaseModel)


# --- DATA-03 -----------------------------------------------------------------


@pytest.mark.parametrize("model", PERSISTED, ids=lambda m: m.__name__)
def test_persisted_entity_declares_schema_version(model: type[BaseModel]) -> None:
    """Vérifie DATA-03 : toute entité persistée déclare `schema_version` dans sa sérialisation."""
    instance = model.model_validate(_minimal(model))

    dumped = instance.model_dump(mode="json")
    assert dumped["schema_version"] == SCHEMA_VERSION


@pytest.mark.parametrize("model", PERSISTED, ids=lambda m: m.__name__)
def test_persisted_entity_schema_lists_schema_version(model: type[BaseModel]) -> None:
    """Vérifie DATA-03 : `schema_version` figure dans le JSON Schema de chaque entité persistée."""
    assert "schema_version" in model.model_json_schema()["properties"]


def test_schema_version_is_semver_with_major_1() -> None:
    """Vérifie DATA-03, DATA-02 : la version de schéma est une version sémantique de majeure 1 (`schemas/v1`)."""
    major, minor, patch = SCHEMA_VERSION.split(".")

    assert major == "1"
    assert minor.isdigit() and patch.isdigit()


# --- GEN-17 ------------------------------------------------------------------


def test_summary_requires_generated_by() -> None:
    """Vérifie GEN-17 : un résumé sans `generated_by` est refusé."""
    with pytest.raises(ValidationError):
        Summary(id="s1", target_id="u01", level="unit", language="fra", text="…")  # type: ignore[call-arg]


@pytest.mark.parametrize("missing", ["provider", "model", "prompt_version"])
def test_generated_by_requires_provider_model_and_prompt_version(missing: str) -> None:
    """Vérifie GEN-17 : `generated_by` exige `provider`, `model` et `prompt_version`."""
    payload = {k: v for k, v in GEN.items() if k != missing}

    with pytest.raises(ValidationError):
        GeneratedBy.model_validate(payload)


@pytest.mark.parametrize("empty", ["provider", "model", "prompt_version"])
def test_generated_by_rejects_empty_values(empty: str) -> None:
    """Vérifie GEN-17 : les trois champs de `generated_by` ne peuvent pas être vides."""
    with pytest.raises(ValidationError):
        GeneratedBy.model_validate({**GEN, empty: ""})


def test_summary_with_generated_by_is_serialised_with_label() -> None:
    """Vérifie GEN-17 : l'étiquette `generated_by` figure dans les données sérialisées d'un résumé."""
    summary = Summary(
        id="s1", target_id="u01", level="unit", language="fra", text="…", generated_by=GEN
    )

    assert summary.model_dump(mode="json")["generated_by"] == GEN


def test_translation_requires_generated_by() -> None:
    """Vérifie GEN-17 : une traduction sans `generated_by` est refusée."""
    with pytest.raises(ValidationError):
        TranslationModel.model_validate(
            {
                "id": "t1",
                "target_type": "summary",
                "target_id": "s1",
                "source_lang": "fra",
                "target_lang": "eng",
                "text": "…",
                "profile_id": "p1",
            }
        )


def test_generated_field_requires_generated_by() -> None:
    """Vérifie GEN-17 : un champ de provenance `generated` sans `generated_by` est refusé."""
    with pytest.raises(ValidationError):
        Field(value="x", source="generated", updated_at=T0)


def test_generated_implicit_entity_requires_generated_by() -> None:
    """Vérifie GEN-17, P10-04 : une entité implicite générée sans `generated_by` est refusée."""
    with pytest.raises(ValidationError):
        ImplicitEntity(name="Alexis de Tocqueville", type="person", source=Provenance.GENERATED)


def test_manual_implicit_entity_does_not_need_generated_by() -> None:
    """Vérifie GEN-17 : une entité saisie à la main n'a pas d'étiquette `generated_by`."""
    entity = ImplicitEntity(name="Démocratie", source=Provenance.MANUAL)

    assert entity.generated_by is None


def test_generated_summary_plan_requires_generated_by() -> None:
    """Vérifie GEN-17 : un plan de résumés produit par un modèle porte `generated_by`."""
    with pytest.raises(ValidationError):
        SummaryPlan(strategy="chapters", rationale="…", source=Provenance.GENERATED)


def test_generated_toc_entry_requires_generated_by() -> None:
    """Vérifie GEN-17 : une entrée de TDM produite par un modèle (P4 visuel) porte `generated_by`."""
    with pytest.raises(ValidationError):
        TocEntry(id="e1", title="Chapitre I", level=1, source=Provenance.GENERATED)


def test_book_fields_match_spec_14_2() -> None:
    """Vérifie DATA-01 : les champs de `Book` sont exactement ceux du §14.2."""
    expected = {
        "slug",
        "sha256",
        "original_filename",
        "owner_id",
        "is_demo",
        "rights_level",
        "current_version",
        "main_language",
        "languages",
        "doc_type",
        "document_kind",
        "state",
        "validation",
        "page_count",
        "cover",
        "metadata_explicit",
        "metadata_implicit",
        "toc",
        "page_offsets",
        "structure",
        "summary_plan",
        "summaries",
        "translations",
        "chunks_uri",
        "chunk_count",
        "usage_summary",
        "schema_version",
    }

    assert set(Book.model_fields) == expected
