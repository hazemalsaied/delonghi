"""Tests de l'étape P4 — brouillon de TDM : signets, méthode textuelle, score (P4-01 à P4-09)."""

from __future__ import annotations

import json
from collections.abc import Sequence
from typing import Any

import pytest

from delonghi.core import paths
from delonghi.core.artifacts import read_model, write_json
from delonghi.core.config import load_config
from delonghi.core.container import Ports, build_ports
from delonghi.core.errors import ConfigError
from delonghi.core.models import (
    Book,
    Bookmark,
    Diagnosis,
    DocType,
    DocumentKind,
    DraftEntry,
    NumberingSystem,
    PageDiagnosis,
    Provenance,
    StepStatus,
    TocDraftResult,
    TocEntry,
)
from delonghi.core.models.preanalysis import AnalyzedPage, PageClassification, PreanalysisResult
from delonghi.core.prompts import PromptRegistry
from delonghi.core.steps.base import StepContext
from delonghi.core.steps.p4_toc_draft import TocDraftStep, entry_from_draft
from delonghi.core.toc.score import level_consistency, monotony, quality_score
from tests.fakes import FakeLLMProvider, FakePage, FakePdf, FakePdfReader, fake_registry

SLUG = "le-petit-prince-a71c0e94"
GOOD = [
    {"title": "Avant-propos", "level": 1, "declared_page_raw": "vii", "kind": "preface"},
    {"title": "Première partie", "level": 1, "declared_page_raw": "1", "kind": "part"},
    {"title": "Chapitre 1", "level": 2, "declared_page_raw": "3", "kind": "chapter"},
    {"title": "Chapitre 2", "level": 2, "declared_page_raw": "40", "kind": "chapter"},
    {"title": "Chapitre 3", "level": 2, "declared_page_raw": "90", "kind": "chapter"},
    {"title": "Conclusion", "level": 1, "declared_page_raw": "180", "kind": "conclusion"},
]
POOR = [
    {"title": "Chapitre", "level": 3, "declared_page_raw": "90"},
    {"title": "Autre", "level": 1, "declared_page_raw": "5"},
]


class FakeVisual:
    def __init__(self, entries: list[TocEntry]) -> None:
        self.entries = entries
        self.calls: list[list[int]] = []

    def __call__(self, ctx: StepContext, toc_pages: Sequence[int]) -> list[TocEntry]:
        self.calls.append(list(toc_pages))
        return self.entries


def _entries(raw: list[dict[str, Any]]) -> list[TocEntry]:
    return [entry_from_draft(i, DraftEntry.model_validate(d)) for i, d in enumerate(raw, start=1)]


def _setup(
    *,
    llm_entries: list[dict[str, Any]] | None = None,
    bookmarks: list[Bookmark] | None = None,
    language: str = "fra",
    toc_pages: tuple[int, ...] = (3,),
    kind: DocumentKind | None = DocumentKind.BOOK,
    page_count: int = 200,
) -> tuple[StepContext, Ports, FakeLLMProvider]:
    pdf = FakePdf(pages=[FakePage(text=f"page {i}") for i in range(1, page_count + 1)])
    registry = fake_registry()
    registry.register("pdf_reader", "pypdfium2", lambda ctx: FakePdfReader(pdf))
    config = load_config()
    ports = build_ports(config, registry)
    light = ports.llm["light"]
    assert isinstance(light, FakeLLMProvider)
    if llm_entries is not None:
        light.script([json.dumps({"entries": llm_entries})])
    ports.storage.write(paths.source_pdf(SLUG), b"%PDF")
    ports.state_store.save_book(
        Book(
            slug=SLUG, sha256="a" * 64, original_filename="x.pdf", owner_id="u1", document_kind=kind
        )
    )
    diagnosis = Diagnosis(
        slug=SLUG,
        sha256="a" * 64,
        original_filename="x.pdf",
        file_size=4,
        page_count=page_count,
        pages=[
            PageDiagnosis(
                index=i, width=595, height=842, char_count=40, alnum_count=40, has_text_layer=True
            )
            for i in range(1, page_count + 1)
        ],
        text_page_ratio=1.0,
        doc_type=DocType.NATIVE,
        main_language=language,
        bookmarks=bookmarks or [],
    )
    write_json(ports.storage, paths.step_file(SLUG, 1, "P0", "diagnosis.json"), diagnosis)
    analyzed = [
        AnalyzedPage(
            index=i,
            position="head",
            source="text_layer",
            text="",
            word_count=0,
            full_page_image=False,
            numbered_line_ratio=0.0,
            classified_by="light",
            classes=[
                PageClassification(
                    label="toc" if i in toc_pages else "body", confidence=0.9, justification="x"
                )
            ],  # type: ignore[arg-type]
            thumbnail="t",
        )
        for i in range(1, 6)
    ]
    write_json(
        ports.storage,
        paths.step_file(SLUG, 1, "P1", "pages.json"),
        PreanalysisResult(
            slug=SLUG, version=1, page_count=page_count, head_pages=5, tail_pages=0, pages=analyzed
        ),
    )
    ctx = StepContext(
        slug=SLUG,
        version=1,
        step_id="P4",
        config=config,
        ports=ports,
        prompts=PromptRegistry.from_repository(),
    )
    return ctx, ports, light


def _draft(ports: Ports) -> TocDraftResult:
    return read_model(ports.storage, paths.step_file(SLUG, 1, "P4", "draft.json"), TocDraftResult)


# --- P4-01, P4-02 --------------------------------------------------------------------------------


def test_bookmarks_strategy() -> None:
    """Vérifie P4-01, P4-02 : des signets d'au moins 3 entrées à pages croissantes sont retenus, sans appel au modèle."""
    bookmarks = [
        Bookmark(title=f"Ch. {i}", level=1, page=p) for i, p in enumerate([5, 30, 90], start=1)
    ]
    ctx, ports, light = _setup(bookmarks=bookmarks)

    TocDraftStep().run(ctx)

    draft = _draft(ports)
    assert draft.strategy == "bookmarks"
    assert [(e.title, e.pdf_page, e.declared_page_system) for e in draft.entries] == [
        ("Ch. 1", 5, NumberingSystem.NONE),
        ("Ch. 2", 30, NumberingSystem.NONE),
        ("Ch. 3", 90, NumberingSystem.NONE),
    ]
    assert light.calls == []


def test_two_bookmarks_are_not_enough() -> None:
    """Vérifie P4-02 : deux signets ne suffisent pas ; la méthode textuelle est utilisée."""
    bookmarks = [Bookmark(title="A", level=1, page=5), Bookmark(title="B", level=1, page=30)]
    ctx, ports, _ = _setup(bookmarks=bookmarks, llm_entries=GOOD)

    TocDraftStep().run(ctx)

    assert _draft(ports).strategy == "textual"


# --- P4-06 ---------------------------------------------------------------------------------------


def test_textual_entries_follow_p4_06() -> None:
    """Vérifie P4-06 : titre, niveau, page imprimée, système de numérotation, valeur, type suggéré, provenance."""
    ctx, ports, light = _setup(llm_entries=GOOD)

    result = TocDraftStep().run(ctx)

    draft = _draft(ports)
    first, second = draft.entries[0], draft.entries[1]
    assert (first.title, first.level, first.declared_page_raw) == ("Avant-propos", 1, "vii")
    assert (first.declared_page_system, first.declared_page_value) == (NumberingSystem.ROMAN, 7)
    assert (second.declared_page_system, second.declared_page_value, second.kind) == (
        NumberingSystem.ARABIC,
        1,
        "part",
    )
    assert first.source is Provenance.EXTRACTED
    assert draft.schema_version and draft.toc_pages == [3]
    assert result.status is StepStatus.DONE
    assert light.calls[0].prompt_name == "p4_toc_textual"
    assert "--- page 3 ---" in light.calls[0].messages[-1].content


# --- P4-07 : score -------------------------------------------------------------------------------


def test_score_rewards_a_monotonic_consistent_toc() -> None:
    """Vérifie P4-07 : une TDM monotone, sans saut de niveau et couvrant le document obtient un score élevé."""
    assert quality_score(_entries(GOOD), page_count=200) >= 0.9


def test_score_penalizes_non_monotonic_pages() -> None:
    """Vérifie P4-07 : des numéros de page décroissants font baisser la monotonie et le score."""
    shuffled = [GOOD[0], GOOD[3], GOOD[2], GOOD[5], GOOD[4], GOOD[1]]
    assert monotony(_entries(shuffled)) < 1
    assert quality_score(_entries(shuffled), 200) < quality_score(_entries(GOOD), 200)


def test_score_penalizes_level_jumps() -> None:
    """Vérifie P4-07 : un saut de plus d'un niveau (1 → 3) ou une première entrée hors niveau 1 est pénalisé."""
    jump = [
        {"title": "A", "level": 1, "declared_page_raw": "1"},
        {"title": "B", "level": 3, "declared_page_raw": "5"},
    ]
    assert level_consistency(_entries(jump)) == 0.5
    assert level_consistency(_entries(POOR)) == 0.5


def test_score_components_and_bounds() -> None:
    """Vérifie P4-07 : TDM vide → 0 ; roman puis arabe ne casse pas la monotonie ; score borné à [0, 1]."""
    assert quality_score([], 100) == 0.0
    assert monotony(_entries(GOOD)) == 1.0
    assert 0.0 <= quality_score(_entries(POOR), 100) <= 1.0


# --- P4-04 : repli visuel ------------------------------------------------------------------------


def test_low_textual_score_requests_visual_and_keeps_the_best() -> None:
    """Vérifie P4-04 : sous le seuil, la méthode visuelle est appliquée et le meilleur résultat retenu."""
    visual = FakeVisual(_entries(GOOD))
    ctx, ports, _ = _setup(llm_entries=POOR, toc_pages=(2, 3))

    TocDraftStep(visual=visual).run(ctx)

    draft = _draft(ports)
    assert visual.calls == [[2, 3]]
    assert draft.strategy == "visual"
    assert set(draft.candidate_scores) == {"textual", "visual"}
    assert draft.candidate_scores["visual"] > draft.candidate_scores["textual"]


def test_good_textual_score_does_not_use_visual() -> None:
    """Vérifie P4-04 : au-dessus du seuil, la méthode visuelle n'est pas utilisée."""
    visual = FakeVisual([])
    ctx, ports, _ = _setup(llm_entries=GOOD)

    TocDraftStep(visual=visual).run(ctx)

    assert visual.calls == []
    assert _draft(ports).strategy == "textual"


def test_arabic_uses_visual_strategy() -> None:
    """Vérifie P4-03 : sans signets exploitables, un document arabe passe par la méthode visuelle."""
    visual = FakeVisual(_entries(GOOD))
    ctx, ports, light = _setup(language="ara")

    TocDraftStep(visual=visual).run(ctx)

    assert _draft(ports).strategy == "visual"
    assert light.calls == []


def test_visual_strategy_must_be_configured() -> None:
    """Vérifie P4-03 : un document arabe exige la stratégie visuelle ; non configurée, c'est une erreur de configuration."""
    ctx, *_ = _setup(language="ara")

    with pytest.raises(ConfigError, match="visual"):
        TocDraftStep(visual=None).run(ctx)


# --- P4-08, P4-09 --------------------------------------------------------------------------------


def test_empty_toc_for_a_book_is_toc_not_found() -> None:
    """Vérifie P4-08 : pour un livre, une TDM vide donne le statut `review` et le motif `TOC_NOT_FOUND`."""
    ctx, ports, light = _setup(toc_pages=())

    result = TocDraftStep().run(ctx)

    draft = _draft(ports)
    assert (draft.entries, draft.status, draft.reason, draft.strategy) == (
        [],
        "review",
        "TOC_NOT_FOUND",
        "none",
    )
    assert result.status is StepStatus.REVIEW
    assert light.calls == []


def test_article_is_skipped() -> None:
    """Vérifie P4-09 : pour un article, l'étape est `skipped`."""
    ctx, ports, _ = _setup(kind=DocumentKind.ARTICLE)

    result = TocDraftStep().run(ctx)

    assert result.status is StepStatus.SKIPPED
    assert not ports.storage.exists(paths.step_file(SLUG, 1, "P4", "draft.json"))


def test_score_exact_value() -> None:
    """Vérifie P4-07 : valeur exacte de la formule documentée sur une TDM de référence."""
    # monotonie 1 (paires romain/arabe ignorées), niveaux 1, nombre 1 (≥ 5), couverture (180 − 1) / 200
    expected = 0.35 + 0.25 + 0.15 + 0.25 * (179 / 200)
    assert quality_score(_entries(GOOD), page_count=200) == pytest.approx(expected, abs=1e-4)


def test_count_saturates_at_five_entries() -> None:
    """Vérifie P4-07 : la composante « nombre d'entrées » sature à 5 entrées."""
    from delonghi.core.toc.score import count_score

    assert count_score(_entries(GOOD[:2])) == 0.4
    assert count_score(_entries(GOOD)) == 1.0


def test_coverage_of_indic_numerals_and_bookmarks() -> None:
    """Vérifie P4-07, P6-03 : la couverture compte les chiffres arabes-indiens et, pour les signets, les pages PDF."""
    from delonghi.core.steps.p4_toc_draft import entries_from_bookmarks
    from delonghi.core.toc.score import coverage

    indic = [
        {"title": "أ", "level": 1, "declared_page_raw": "١"},
        {"title": "ب", "level": 1, "declared_page_raw": "١٠٠"},
    ]
    assert coverage(_entries(indic), 200) == pytest.approx(99 / 200)
    marks = entries_from_bookmarks(
        [Bookmark(title=t, level=1, page=p) for t, p in (("a", 10), ("b", 110))]
    )
    assert coverage(marks, 200) == pytest.approx(0.5)


def test_model_returning_no_entry_is_toc_not_found() -> None:
    """Vérifie P4-08 : si le modèle ne trouve aucune entrée sur les pages `toc`, la TDM est vide et à revoir."""
    ctx, ports, _ = _setup(llm_entries=[])
    visual = FakeVisual([])  # an empty textual result also triggers the visual fallback (P4-04)

    result = TocDraftStep(visual=visual).run(ctx)

    assert (_draft(ports).reason, result.status) == ("TOC_NOT_FOUND", StepStatus.REVIEW)
    assert visual.calls == [[3]]
