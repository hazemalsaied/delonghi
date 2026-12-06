"""Tests de `benchmarks.summaries.run` : découverte des cas du corpus, jugement d'un
cas (base extractive, prompt, schéma de sortie) et exécution sans cas (QA-09)."""

from __future__ import annotations

from pathlib import Path

import pytest

from benchmarks.summaries import run
from benchmarks.summaries.extractive import extractive_summary
from benchmarks.summaries.schemas import JudgeScore
from delonghi.core.config import load_config
from delonghi.core.container import build_ports
from delonghi.core.errors import InvalidModelOutputError
from delonghi.core.ports import TokenUsage
from delonghi.core.prompts import PromptRegistry
from tests.fakes import FakeLLMProvider, fake_registry

# --- discover_cases ----------------------------------------------------------------------------


def test_discover_cases_pairs_each_source_with_its_summary(tmp_path: Path) -> None:
    """Vérifie QA-09 : chaque cas du corpus associe `{id}_source.txt` et
    `{id}_summary.txt`, triés par identifiant."""
    (tmp_path / "beta_source.txt").write_text("Texte source bêta.", encoding="utf-8")
    (tmp_path / "beta_summary.txt").write_text("Résumé bêta.", encoding="utf-8")
    (tmp_path / "alpha_source.txt").write_text("Texte source alpha.", encoding="utf-8")
    (tmp_path / "alpha_summary.txt").write_text("Résumé alpha.", encoding="utf-8")

    cases = run.discover_cases(tmp_path)

    assert [c[0] for c in cases] == ["alpha", "beta"]
    assert cases[0] == ("alpha", "Texte source alpha.", "Résumé alpha.")
    assert cases[1] == ("beta", "Texte source bêta.", "Résumé bêta.")


def test_discover_cases_ignores_a_source_without_a_matching_summary(tmp_path: Path) -> None:
    """Vérifie QA-09 : un fichier source sans résumé correspondant est ignoré plutôt
    que de faire échouer la découverte du corpus."""
    (tmp_path / "orphan_source.txt").write_text("Texte sans résumé.", encoding="utf-8")

    assert run.discover_cases(tmp_path) == []


def test_discover_cases_on_missing_directory_returns_empty(tmp_path: Path) -> None:
    """Vérifie QA-09 : un répertoire de cas absent ne produit aucun cas, sans erreur
    — permet à `main()` d'écrire un rapport vide sans corpus fourni."""
    assert run.discover_cases(tmp_path / "does-not-exist") == []


# --- judge_case --------------------------------------------------------------------------------


def test_judge_case_returns_judge_score_and_extractive_baseline() -> None:
    """Vérifie QA-09 : juger un cas renvoie à la fois le score du LLM juge et la base
    extractive calculée sur le texte source, utilisée comme repère de couverture."""
    source_text = (
        "Le roi gouverne le royaume avec sagesse. "
        "Le royaume prospère sous son règne. "
        "Un conseiller trahit le roi en secret. "
        "Le royaume traverse une grave crise économique."
    )
    summary = "Le roi gouverne sagement mais un conseiller le trahit."
    expected_score = JudgeScore(fidelity=0.85, coverage=0.75, rationale="Fidèle et complet.")

    config = load_config({})
    ports = build_ports(config, fake_registry())
    strong = ports.llm["strong"]
    assert isinstance(strong, FakeLLMProvider)
    strong.script([expected_score])
    prompts = PromptRegistry.from_repository()

    score, baseline = run.judge_case(ports, prompts, source_text, summary)

    assert score == expected_score
    assert baseline == extractive_summary(source_text)


def test_judge_case_sends_the_eval_summary_judge_prompt_variables() -> None:
    """Vérifie QA-09 : le juge reçoit le texte source, la base extractive et le
    résumé à juger, via le prompt `eval_summary_judge` v1 (STEP-04)."""
    source_text = "Phrase une. Phrase deux. Phrase trois. Phrase quatre."
    summary = "Résumé court."
    score = JudgeScore(fidelity=0.5, coverage=0.5, rationale="r")

    config = load_config({})
    ports = build_ports(config, fake_registry())
    strong = ports.llm["strong"]
    assert isinstance(strong, FakeLLMProvider)
    strong.script([score])
    prompts = PromptRegistry.from_repository()

    run.judge_case(ports, prompts, source_text, summary)

    [request] = strong.calls
    assert request.prompt_name == "eval_summary_judge"
    assert request.prompt_version == "v1"
    sent_text = " ".join(m.content for m in request.messages)
    assert source_text in sent_text
    assert summary in sent_text
    assert extractive_summary(source_text) in sent_text


def test_judge_case_raises_invalid_model_output_when_response_is_not_a_judge_score() -> None:
    """Vérifie QA-09, AI-04 : si le juge ne renvoie pas une sortie conforme au schéma
    `JudgeScore`, `InvalidModelOutputError` est levée plutôt qu'un score invalide
    silencieusement accepté."""
    config = load_config({})
    ports = build_ports(config, fake_registry())
    strong = ports.llm["strong"]
    assert isinstance(strong, FakeLLMProvider)
    strong.script([TokenUsage(input_tokens=1, output_tokens=1)])
    prompts = PromptRegistry.from_repository()

    with pytest.raises(InvalidModelOutputError):
        run.judge_case(ports, prompts, "Texte source.", "Résumé.")


# --- main sans cas -------------------------------------------------------------------------------


def test_main_writes_an_empty_report_without_any_case_and_calls_no_model(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Vérifie QA-09, QA-06 : sans cas dans le corpus, `main()` écrit un rapport vide
    et affiche un message, sans construire de `Ports` ni appeler aucun modèle — donc
    sans appel réseau ni identifiant requis."""
    monkeypatch.setattr(run, "CASES_DIR", tmp_path / "cases")
    report_path = tmp_path / "report.md"
    monkeypatch.setattr(run, "REPORT_PATH", report_path)

    run.main()

    content = report_path.read_text(encoding="utf-8")
    assert "no case" in content.lower() or "aucun cas" in content.lower()


# --- constantes -----------------------------------------------------------------------------------


def test_slug_constant_matches_the_required_slug_pattern() -> None:
    """Vérifie QA-09 : `SLUG` respecte le motif `Slug` du noyau (un suffixe
    hexadécimal de 8 caractères est obligatoire), condition déjà manquée par erreur
    dans le benchmark OCR avant sa correction."""
    import re

    assert re.fullmatch(r"^[a-z0-9]+(?:-[a-z0-9]+)*-[0-9a-f]{8}$", run.SLUG)


def test_judge_prompt_constant_points_to_eval_summary_judge_v1() -> None:
    """Vérifie QA-09 : `JUDGE_PROMPT` désigne le prompt `eval_summary_judge` en
    version 1, celui que `judge_case` doit utiliser."""
    assert run.JUDGE_PROMPT == ("eval_summary_judge", 1)


@pytest.mark.live
def test_benchmark_runs_over_the_real_cases() -> None:
    """Vérifie QA-09 : exécution réelle sur les cas fournis (appel réel au modèle
    `strong`). Ignoré faute de cas fournis dans `benchmarks/summaries/cases/` (voir
    README.md)."""
    cases = run.discover_cases(run.CASES_DIR)
    if not cases:
        pytest.skip(f"no case in {run.CASES_DIR}: see benchmarks/summaries/README.md")

    run.main()

    assert run.REPORT_PATH.is_file()
    assert "fidélité" in run.REPORT_PATH.read_text(encoding="utf-8").lower()
