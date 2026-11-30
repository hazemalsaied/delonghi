"""Tests de la provenance des valeurs (GEN-14, GEN-15)."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from delonghi.core.models import Field, GeneratedBy, Provenance, merge_field

T0 = datetime(2026, 1, 1, tzinfo=UTC)
GEN = GeneratedBy(provider="deepseek", model="deepseek-chat", prompt_version="p3_metadata.v1")


def _field(source: str, value: object = "x", confidence: float | None = 0.9) -> Field:
    return Field(value=value, source=source, confidence=confidence, updated_at=T0)


# --- GEN-14 : confiance ------------------------------------------------------


@pytest.mark.parametrize("confidence", [0.0, 0.5, 1.0, None])
def test_field_accepts_confidence_within_unit_interval(confidence: float | None) -> None:
    """Vérifie GEN-14 : une confiance dans [0, 1] (bornes incluses) ou absente est acceptée."""
    assert _field("page:3", confidence=confidence).confidence == confidence


@pytest.mark.parametrize("confidence", [-0.01, 1.01, 2.0, -1.0])
def test_field_rejects_confidence_outside_unit_interval(confidence: float) -> None:
    """Vérifie GEN-14 : une confiance hors de [0, 1] est refusée."""
    with pytest.raises(ValidationError):
        _field("page:3", confidence=confidence)


# --- GEN-14 : source et provenance -------------------------------------------


@pytest.mark.parametrize(
    ("source", "provenance"),
    [
        ("page:1", Provenance.EXTRACTED),
        ("page:245", Provenance.EXTRACTED),
        ("xmp", Provenance.EXTRACTED),
        ("external:openlibrary", Provenance.EXTERNAL),
        ("external:googlebooks", Provenance.EXTERNAL),
        ("manual", Provenance.MANUAL),
    ],
)
def test_field_source_maps_to_provenance(source: str, provenance: Provenance) -> None:
    """Vérifie GEN-14 : chaque source de P3-07 se rattache à une provenance `extracted`, `external` ou `manual`."""
    assert _field(source).provenance is provenance


def test_generated_field_has_generated_provenance() -> None:
    """Vérifie GEN-14 : une valeur produite par un modèle porte la provenance `generated`."""
    field = Field(value="x", source="generated", confidence=0.7, generated_by=GEN, updated_at=T0)

    assert field.provenance is Provenance.GENERATED


@pytest.mark.parametrize(
    "source",
    [
        "",
        "unknown",
        "page:",
        "page:0",
        "page:-1",
        "page:abc",
        "external:",
        "external:wikipedia",
        "MANUAL",
        "xmp ",
    ],
)
def test_field_rejects_unknown_source(source: str) -> None:
    """Vérifie GEN-14 : une source inconnue ou mal formée est refusée."""
    with pytest.raises(ValidationError):
        _field(source)


def test_provenance_has_exactly_the_four_spec_values() -> None:
    """Vérifie GEN-14 : la provenance prend ses valeurs parmi `extracted`, `external`, `generated`, `manual`."""
    assert {p.value for p in Provenance} == {"extracted", "external", "generated", "manual"}


def test_field_defaults_to_empty_confirmations_and_alternatives() -> None:
    """Vérifie GEN-14 : un champ expose `confirmed_by[]` et `alternatives[]`, vides par défaut."""
    field = _field("page:2")

    assert field.confirmed_by == []
    assert field.alternatives == []


# --- GEN-15 : une valeur manuelle n'est jamais écrasée -----------------------


@pytest.mark.parametrize("incoming_source", ["page:4", "xmp", "external:openlibrary"])
def test_merge_keeps_manual_value_against_automatic_value(incoming_source: str) -> None:
    """Vérifie GEN-15 : une valeur `manual` existante n'est pas écrasée par une valeur automatique."""
    existing = _field("manual", value="Titre corrigé", confidence=1.0)
    incoming = _field(incoming_source, value="Titre détecté")

    assert merge_field(existing, incoming) == existing


def test_merge_keeps_manual_value_against_generated_value() -> None:
    """Vérifie GEN-15 : une valeur `manual` existante n'est pas écrasée par une valeur générée."""
    existing = _field("manual", value="Histoire", confidence=1.0)
    incoming = Field(value="Philosophie", source="generated", generated_by=GEN, updated_at=T0)

    assert merge_field(existing, incoming) == existing


def test_merge_replaces_automatic_value_with_newer_automatic_value() -> None:
    """Vérifie GEN-15 : une valeur automatique peut être remplacée par une nouvelle exécution automatique."""
    existing = _field("xmp", value="Ancien", confidence=0.4)
    incoming = _field("page:3", value="Nouveau", confidence=0.9)

    assert merge_field(existing, incoming) == incoming


def test_merge_replaces_manual_value_with_newer_manual_value() -> None:
    """Vérifie GEN-15 : une correction manuelle peut remplacer une valeur manuelle antérieure."""
    existing = _field("manual", value="Premier", confidence=1.0)
    incoming = _field("manual", value="Second", confidence=1.0)

    assert merge_field(existing, incoming) == incoming


def test_merge_without_existing_value_returns_incoming() -> None:
    """Vérifie GEN-15 : en l'absence de valeur existante, la valeur entrante est retenue."""
    incoming = _field("page:1")

    assert merge_field(None, incoming) == incoming
