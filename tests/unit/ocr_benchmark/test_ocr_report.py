"""Tests de `benchmarks.ocr.report` : agrégation du temps et du coût par page et par
moteur (QA-08)."""

from __future__ import annotations

import pytest

from benchmarks.ocr.report import PageResult, render_report, summarize


def _results() -> list[PageResult]:
    return [
        PageResult("p01", "tesseract", cer=0.1, wer=0.2, duration_s=1.0, cost_usd=0.0),
        PageResult("p02", "tesseract", cer=0.3, wer=0.4, duration_s=2.0, cost_usd=0.0),
        PageResult(
            "p01", "deepseek-v4.1-flash-maas", cer=0.0, wer=0.0, duration_s=3.0, cost_usd=0.01
        ),
        PageResult(
            "p02", "deepseek-v4.1-flash-maas", cer=0.02, wer=0.0, duration_s=5.0, cost_usd=0.02
        ),
    ]


def test_summarize_aggregates_time_and_cost_per_engine() -> None:
    """Vérifie QA-08 : le rapport agrège le temps et le coût par moteur, moyennés par
    page pour le temps et sommés pour le coût."""
    summaries = summarize(_results())

    by_engine = {s.engine: s for s in summaries}
    assert by_engine["tesseract"].pages == 2
    assert by_engine["tesseract"].mean_duration_s == 1.5
    assert by_engine["tesseract"].total_cost_usd == 0.0
    assert by_engine["deepseek-v4.1-flash-maas"].mean_duration_s == 4.0
    assert by_engine["deepseek-v4.1-flash-maas"].total_cost_usd == 0.03


def test_summarize_averages_cer_and_wer_per_engine() -> None:
    """Vérifie QA-08 : le CER et le WER moyens sont calculés par moteur."""
    summaries = {s.engine: s for s in summarize(_results())}

    assert summaries["tesseract"].mean_cer == 0.2
    assert summaries["tesseract"].mean_wer == pytest.approx(0.3)


def test_render_report_lists_every_engine_and_every_page() -> None:
    """Vérifie QA-08 : le rapport Markdown liste chaque moteur dans le résumé et
    chaque page dans le détail."""
    report = render_report(_results())

    assert "tesseract" in report
    assert "deepseek-v4.1-flash-maas" in report
    assert report.count("p01") == 2  # once per engine, in the detail table
    assert report.count("p02") == 2


def test_render_report_on_an_empty_corpus_says_so_without_crashing() -> None:
    """Vérifie QA-08 : sans aucune page, le rapport l'indique clairement plutôt que de
    produire un tableau vide ou de lever une erreur."""
    report = render_report([])

    assert "No page" in report
