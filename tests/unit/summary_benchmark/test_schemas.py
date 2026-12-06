"""Tests de `benchmarks.summaries.schemas.JudgeScore` : sortie structurée du LLM
juge, validée par Pydantic (QA-09)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from benchmarks.summaries.schemas import JudgeScore


def test_judge_score_accepts_valid_bounded_values() -> None:
    """Vérifie QA-09 : `fidelity` et `coverage` entre 0 et 1, avec une justification
    non vide, sont acceptés."""
    score = JudgeScore(fidelity=0.9, coverage=0.8, rationale="Fidèle, couvre l'essentiel.")
    assert score.fidelity == 0.9
    assert score.coverage == 0.8
    assert score.rationale == "Fidèle, couvre l'essentiel."


@pytest.mark.parametrize("fidelity", [0.0, 1.0])
def test_judge_score_accepts_boundary_values_for_fidelity(fidelity: float) -> None:
    """Vérifie QA-09 : les bornes 0 et 1 sont des valeurs valides pour `fidelity`."""
    score = JudgeScore(fidelity=fidelity, coverage=0.5, rationale="r")
    assert score.fidelity == fidelity


@pytest.mark.parametrize("coverage", [0.0, 1.0])
def test_judge_score_accepts_boundary_values_for_coverage(coverage: float) -> None:
    """Vérifie QA-09 : les bornes 0 et 1 sont des valeurs valides pour `coverage`."""
    score = JudgeScore(fidelity=0.5, coverage=coverage, rationale="r")
    assert score.coverage == coverage


@pytest.mark.parametrize("fidelity", [-0.0001, 1.0001, -1.0, 2.0])
def test_judge_score_rejects_fidelity_out_of_bounds(fidelity: float) -> None:
    """Vérifie QA-09 : une `fidelity` hors de [0, 1] lève une erreur de validation."""
    with pytest.raises(ValidationError):
        JudgeScore(fidelity=fidelity, coverage=0.5, rationale="r")


@pytest.mark.parametrize("coverage", [-0.0001, 1.0001, -1.0, 2.0])
def test_judge_score_rejects_coverage_out_of_bounds(coverage: float) -> None:
    """Vérifie QA-09 : une `coverage` hors de [0, 1] lève une erreur de validation."""
    with pytest.raises(ValidationError):
        JudgeScore(fidelity=0.5, coverage=coverage, rationale="r")


def test_judge_score_rejects_empty_rationale() -> None:
    """Vérifie QA-09 : une justification vide lève une erreur de validation — le
    rapport et l'échantillonnage humain (QA-09) dépendent d'une justification
    exploitable."""
    with pytest.raises(ValidationError):
        JudgeScore(fidelity=0.5, coverage=0.5, rationale="")
