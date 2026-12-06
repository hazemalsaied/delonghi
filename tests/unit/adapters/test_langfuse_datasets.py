"""Tests de `delonghi.adapters.providers.langfuse_datasets` : jeux de données
Langfuse alimentés depuis `benchmarks/` (OBS-16), scores de l'évaluation des résumés
rattachés aux générations (OBS-15, QA-09), et suivi du quota mensuel (OBS-18)."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

import pytest

from delonghi.adapters.providers.langfuse_datasets import (
    LANGFUSE_FREE_QUOTA_UNITS_PER_MONTH,
    add_dataset_item,
    ensure_dataset,
    exceeds_quota,
    langfuse_client_from_env,
    project_monthly_units,
    record_judge_scores,
)

LOGGER_NAME = "delonghi.adapters.providers.langfuse_datasets"


# --- client Langfuse simulé (API jeux de données + scores) ------------------------------------


@dataclass
class SimulatedGeneration:
    trace_id: str
    id: str
    ended: bool = False

    def end(self) -> None:
        self.ended = True


@dataclass
class SimulatedLangfuseDatasets:
    """Imite les méthodes du SDK Langfuse utilisées pour les jeux de données et les
    scores, absentes de `SimulatedLangfuse` (tests des traceurs)."""

    datasets: dict[str, Any] = field(default_factory=dict)
    items: list[dict[str, Any]] = field(default_factory=list)
    scores: list[dict[str, Any]] = field(default_factory=list)
    generations: list[SimulatedGeneration] = field(default_factory=list)
    fail_get_dataset: bool = False
    fail_create_dataset: bool = False
    fail_create_dataset_item: bool = False
    fail_start_generation: bool = False
    fail_create_score: bool = False

    def get_dataset(self, name: str) -> Any:
        if self.fail_get_dataset:
            raise LookupError(f"no dataset {name}")
        return self.datasets[name]

    def create_dataset(self, *, name: str, description: str | None = None) -> Any:
        if self.fail_create_dataset:
            raise ConnectionError("langfuse unreachable")
        dataset = {"name": name, "description": description}
        self.datasets[name] = dataset
        return dataset

    def create_dataset_item(
        self,
        *,
        dataset_name: str,
        input: Any,
        expected_output: Any = None,
        metadata: Any = None,
    ) -> Any:
        if self.fail_create_dataset_item:
            raise ConnectionError("langfuse unreachable")
        item = {
            "dataset_name": dataset_name,
            "input": input,
            "expected_output": expected_output,
            "metadata": metadata,
        }
        self.items.append(item)
        return item

    def start_generation(self, *, name: str, input: Any, output: Any) -> SimulatedGeneration:
        if self.fail_start_generation:
            raise ConnectionError("langfuse unreachable")
        generation = SimulatedGeneration(trace_id=f"trace-{len(self.generations)}", id=name)
        self.generations.append(generation)
        return generation

    def create_score(self, **kwargs: Any) -> None:
        if self.fail_create_score:
            raise ConnectionError("langfuse unreachable")
        self.scores.append(kwargs)


# --- langfuse_client_from_env -----------------------------------------------------------------


def test_client_from_env_is_none_without_public_key() -> None:
    """Vérifie OBS-16 : sans `LANGFUSE_PUBLIC_KEY`, aucun client n'est construit."""
    assert langfuse_client_from_env({"LANGFUSE_SECRET_KEY": "sk"}) is None


def test_client_from_env_is_none_without_secret_key() -> None:
    """Vérifie OBS-16 : sans `LANGFUSE_SECRET_KEY`, aucun client n'est construit."""
    assert langfuse_client_from_env({"LANGFUSE_PUBLIC_KEY": "pk"}) is None


def test_client_from_env_is_none_without_any_key() -> None:
    """Vérifie OBS-16 : sans aucune des deux clés, aucun client n'est construit."""
    assert langfuse_client_from_env({}) is None


def test_client_from_env_builds_client_with_both_keys() -> None:
    """Vérifie OBS-16 : avec les deux clés présentes, `client_factory` est appelée
    avec `public_key` et `secret_key`, et son résultat est renvoyé."""
    built: dict[str, Any] = {}

    def factory(**kwargs: Any) -> str:
        built.update(kwargs)
        return "the-client"

    env = {"LANGFUSE_PUBLIC_KEY": "pk", "LANGFUSE_SECRET_KEY": "sk"}
    client = langfuse_client_from_env(env, client_factory=factory)

    assert client == "the-client"
    assert built["public_key"] == "pk"
    assert built["secret_key"] == "sk"


# --- ensure_dataset ----------------------------------------------------------------------------


def test_ensure_dataset_returns_existing_dataset_without_recreating_it() -> None:
    """Vérifie OBS-16 : si le jeu de données existe déjà, il est renvoyé tel quel,
    sans appel à `create_dataset`."""
    client = SimulatedLangfuseDatasets(datasets={"summaries-eval": {"name": "summaries-eval"}})

    dataset = ensure_dataset(client, "summaries-eval")

    assert dataset == {"name": "summaries-eval"}
    assert client.datasets["summaries-eval"] == {"name": "summaries-eval"}


def test_ensure_dataset_creates_it_when_absent() -> None:
    """Vérifie OBS-16 : si `get_dataset` lève (jeu de données absent), le jeu de
    données est créé avec son nom et sa description."""
    client = SimulatedLangfuseDatasets(fail_get_dataset=True)

    dataset = ensure_dataset(client, "summaries-eval", description="Cas de référence")

    assert dataset == {"name": "summaries-eval", "description": "Cas de référence"}
    assert client.datasets["summaries-eval"] == dataset


def test_ensure_dataset_swallows_creation_failure_and_logs_warning(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Vérifie OBS-16 : si le jeu de données est absent ET que sa création échoue
    (panne du client), l'erreur est avalée et journalisée en `warning`, jamais
    propagée (benchmark `benchmarks/summaries/` ne doit jamais échouer pour cette
    raison)."""
    client = SimulatedLangfuseDatasets(fail_get_dataset=True, fail_create_dataset=True)

    with caplog.at_level(logging.WARNING, logger=LOGGER_NAME):
        result = ensure_dataset(client, "summaries-eval")

    assert result is None
    assert any(r.levelno == logging.WARNING for r in caplog.records)


# --- add_dataset_item --------------------------------------------------------------------------


def test_add_dataset_item_forwards_input_expected_output_and_metadata() -> None:
    """Vérifie OBS-16 : un cas de `benchmarks/summaries/` alimente le jeu de données
    avec son entrée, sa sortie attendue et ses métadonnées."""
    client = SimulatedLangfuseDatasets()

    item = add_dataset_item(
        client,
        "summaries-eval",
        input={"source_text": "texte"},
        expected_output={"summary": "résumé"},
        metadata={"case": "alpha"},
    )

    assert item == {
        "dataset_name": "summaries-eval",
        "input": {"source_text": "texte"},
        "expected_output": {"summary": "résumé"},
        "metadata": {"case": "alpha"},
    }
    assert client.items == [item]


def test_add_dataset_item_swallows_failure_and_logs_warning(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Vérifie OBS-16 : une panne Langfuse lors de l'alimentation du jeu de données
    est avalée et journalisée, jamais propagée."""
    client = SimulatedLangfuseDatasets(fail_create_dataset_item=True)

    with caplog.at_level(logging.WARNING, logger=LOGGER_NAME):
        result = add_dataset_item(client, "summaries-eval", input={"a": 1})

    assert result is None
    assert any(r.levelno == logging.WARNING for r in caplog.records)


# --- record_judge_scores -----------------------------------------------------------------------


def test_record_judge_scores_creates_a_generation_and_ends_it() -> None:
    """Vérifie OBS-15 : les scores du juge sont rattachés à une génération Langfuse,
    créée explicitement puis clôturée."""
    client = SimulatedLangfuseDatasets()

    record_judge_scores(
        client,
        name="summary_eval",
        source_text="texte source",
        summary="résumé jugé",
        fidelity=0.9,
        coverage=0.7,
        rationale="Fidèle, couvre l'essentiel.",
    )

    [generation] = client.generations
    assert generation.ended is True


def test_record_judge_scores_sends_fidelity_and_coverage_as_two_numeric_scores() -> None:
    """Vérifie OBS-15 : fidélité et couverture sont publiées comme deux scores
    Langfuse numériques distincts, rattachés à la même génération (`trace_id`,
    `observation_id`)."""
    client = SimulatedLangfuseDatasets()

    record_judge_scores(
        client,
        name="summary_eval",
        source_text="texte source",
        summary="résumé jugé",
        fidelity=0.9,
        coverage=0.7,
        rationale="Fidèle, couvre l'essentiel.",
    )

    [generation] = client.generations
    assert len(client.scores) == 2
    by_name = {score["name"]: score for score in client.scores}
    assert set(by_name) == {"summary_eval_fidelity", "summary_eval_coverage"}

    fidelity_score = by_name["summary_eval_fidelity"]
    assert fidelity_score["value"] == 0.9
    assert fidelity_score["trace_id"] == generation.trace_id
    assert fidelity_score["observation_id"] == generation.id
    assert fidelity_score["data_type"] == "NUMERIC"

    coverage_score = by_name["summary_eval_coverage"]
    assert coverage_score["value"] == 0.7
    assert coverage_score["trace_id"] == generation.trace_id
    assert coverage_score["observation_id"] == generation.id
    assert coverage_score["data_type"] == "NUMERIC"
    assert coverage_score["comment"] == "Fidèle, couvre l'essentiel."


def test_record_judge_scores_swallows_generation_failure(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Vérifie OBS-15, OBS-13 : une panne lors de la création de la génération est
    avalée et journalisée, jamais propagée (une évaluation ne doit jamais faire
    échouer le benchmark)."""
    client = SimulatedLangfuseDatasets(fail_start_generation=True)

    with caplog.at_level(logging.WARNING, logger=LOGGER_NAME):
        record_judge_scores(
            client,
            name="summary_eval",
            source_text="texte",
            summary="résumé",
            fidelity=0.5,
            coverage=0.5,
            rationale="r",
        )

    assert client.scores == []
    assert any(r.levelno == logging.WARNING for r in caplog.records)


def test_record_judge_scores_swallows_score_failure(caplog: pytest.LogCaptureFixture) -> None:
    """Vérifie OBS-15, OBS-13 : une panne lors de la publication d'un score
    (`create_score`) est avalée et journalisée, jamais propagée — y compris quand la
    génération, elle, a réussi."""
    client = SimulatedLangfuseDatasets(fail_create_score=True)

    with caplog.at_level(logging.WARNING, logger=LOGGER_NAME):
        record_judge_scores(
            client,
            name="summary_eval",
            source_text="texte",
            summary="résumé",
            fidelity=0.5,
            coverage=0.5,
            rationale="r",
        )

    assert client.scores == []
    [generation] = client.generations
    assert generation.ended is True
    assert any(r.levelno == logging.WARNING for r in caplog.records)


# --- OBS-18 : quota --------------------------------------------------------------------------


def test_free_quota_constant_is_fifty_thousand_units_per_month() -> None:
    """Vérifie OBS-18 : le quota de l'offre gratuite Langfuse (Hobby) est fixé à
    50 000 unités par mois (ADR-017)."""
    assert LANGFUSE_FREE_QUOTA_UNITS_PER_MONTH == 50_000


def test_project_monthly_units_multiplies_units_per_document_by_volume() -> None:
    """Vérifie OBS-18 : le volume mensuel projeté est le produit des unités par
    document et du nombre de documents mensuels."""
    assert project_monthly_units(units_per_document=300, documents_per_month=100) == 30_000


def test_exceeds_quota_is_false_exactly_at_the_quota() -> None:
    """Vérifie OBS-18 : une projection égale au quota ne le dépasse pas (borne)."""
    assert exceeds_quota(LANGFUSE_FREE_QUOTA_UNITS_PER_MONTH) is False


def test_exceeds_quota_is_true_just_above_the_quota() -> None:
    """Vérifie OBS-18 : une projection d'une seule unité au-dessus du quota le
    dépasse (borne)."""
    assert exceeds_quota(LANGFUSE_FREE_QUOTA_UNITS_PER_MONTH + 1) is True


def test_exceeds_quota_uses_a_custom_quota_when_given() -> None:
    """Vérifie OBS-18 : un quota personnalisé (autre que celui de l'offre gratuite
    Langfuse) peut être fourni explicitement."""
    assert exceeds_quota(101, quota=100) is True
    assert exceeds_quota(100, quota=100) is False
