"""Tests de `benchmarks.ocr.run` : découverte des pages du corpus, et exécution réelle
sur Tesseract, DeepSeek-V4.1-Flash (Vertex AI) et Gemini (QA-08)."""

from __future__ import annotations

from pathlib import Path

import pytest

from benchmarks.ocr import run


def test_discover_pages_pairs_each_image_with_its_reference_text(tmp_path: Path) -> None:
    """Vérifie QA-08 : chaque image du corpus est appariée avec son fichier de
    transcription de référence de même nom (`pNN.<ext>` + `pNN.txt`)."""
    (tmp_path / "p01.png").write_bytes(b"fake-png-bytes")
    (tmp_path / "p01.txt").write_text("Texte de référence un.", encoding="utf-8")
    (tmp_path / "p02.jpg").write_bytes(b"fake-jpg-bytes")
    (tmp_path / "p02.txt").write_text("Texte de référence deux.", encoding="utf-8")

    pages = run.discover_pages(tmp_path)

    assert [p[0] for p in pages] == ["p01", "p02"]
    assert pages[0][1] == b"fake-png-bytes"
    assert pages[0][2] == "Texte de référence un."


def test_discover_pages_ignores_a_reference_without_an_image(tmp_path: Path) -> None:
    """Vérifie QA-08 : une transcription sans image correspondante est ignorée plutôt
    que de faire échouer la découverte du corpus."""
    (tmp_path / "orphan.txt").write_text("Sans image.", encoding="utf-8")

    assert run.discover_pages(tmp_path) == []


def test_main_writes_an_empty_report_without_any_page(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Vérifie QA-08 : sans page dans le corpus, `main()` écrit un rapport vide,
    sans jamais appeler un moteur (aucun appel réseau, QA-06)."""
    monkeypatch.setattr(run, "PAGES_DIR", tmp_path / "pages")
    report_path = tmp_path / "report.md"
    monkeypatch.setattr(run, "REPORT_PATH", report_path)

    run.main()

    assert "No page" in report_path.read_text(encoding="utf-8")


def test_every_configured_vision_model_has_a_known_price() -> None:
    """Vérifie QA-08 : chaque modèle de `VISION_MODELS` (DeepSeek-V4.1-Flash, Gemini)
    a un prix connu dans `config/pricing.yaml` — sans ce contrôle, un identifiant de
    modèle erroné ne se révèle qu'à l'exécution réelle (`PriceUnknownError`), bien
    après que ce test aurait pu le détecter sans réseau ni identifiants."""
    from delonghi.core.pricing import check_model_prices, load_pricing

    grid = load_pricing(run.PRICING_PATH)
    for spec in run.VISION_MODELS.values():
        check_model_prices(grid, spec["provider"], spec["model"])


@pytest.mark.live
def test_benchmark_runs_over_the_real_corpus() -> None:
    """Vérifie QA-08 : exécution réelle sur le jeu de pages (Tesseract,
    DeepSeek-V4.1-Flash sur Vertex AI, Gemini). Ignoré faute de corpus fourni par
    l'humain dans `benchmarks/ocr/pages/` (voir README.md)."""
    pages = run.discover_pages(run.PAGES_DIR)
    if not pages:
        pytest.skip(f"no page in {run.PAGES_DIR}: see benchmarks/ocr/README.md")

    run.main()

    assert run.REPORT_PATH.is_file()
    assert "tesseract" in run.REPORT_PATH.read_text(encoding="utf-8")
