"""Tests de la méthode visuelle de lecture de la TDM (P4-03, P4-05, P4-06)."""

from __future__ import annotations

import json

from delonghi.core import paths
from delonghi.core.artifacts import read_model
from delonghi.core.models import NumberingSystem, Provenance, TocDraftResult
from delonghi.core.steps.base import StepContext
from delonghi.core.steps.p4_toc_draft import TocDraftStep, VisionTocStrategy
from tests.fakes import FakePdf, FakeVisionProvider
from tests.unit.steps.test_p4_toc_draft import SLUG, _setup

PAGE_2 = {
    "entries": [
        {"title": "المقدمة", "level": 1, "declared_page_raw": "٥", "kind": "introduction"},
        {"title": "الفصل الأول: الدولة", "level": 1, "declared_page_raw": "١٥", "kind": "chapter"},
        {"title": "الدولة والمجتمع", "level": 2, "declared_page_raw": "٢٢"},
    ]
}
PAGE_3 = {
    "entries": [
        {"title": "الفصل الثاني: الحرية", "level": 1, "declared_page_raw": "٦٠", "kind": "chapter"},
        {"title": "الخاتمة", "level": 1, "declared_page_raw": "١٨٠", "kind": "conclusion"},
    ]
}


def _vision(ctx: StepContext, *pages: dict[str, object]) -> FakeVisionProvider:
    vision = ctx.ports.vision
    assert isinstance(vision, FakeVisionProvider)
    vision.script([json.dumps(page) for page in pages])
    return vision


def _pdf(ctx: StepContext) -> FakePdf:
    document = ctx.ports.pdf_reader.open(b"")
    assert isinstance(document, FakePdf)
    return document


def test_arabic_book_without_bookmarks_uses_visual() -> None:
    """Vérifie P4-03 : un livre arabe sans signets exploitables passe par la stratégie visuelle (par défaut)."""
    ctx, ports, light = _setup(language="ara", toc_pages=(2, 3))
    _vision(ctx, PAGE_2, PAGE_3)

    TocDraftStep().run(ctx)

    draft = read_model(ports.storage, paths.step_file(SLUG, 1, "P4", "draft.json"), TocDraftResult)
    assert draft.strategy == "visual"
    assert light.calls == []


def test_toc_pages_captured_as_200_dpi_png() -> None:
    """Vérifie P4-05, NAM-10 : les pages `toc` sont capturées en PNG à 200 dpi dans `04_toc/pages/` et soumises à la vision."""
    ctx, ports, _ = _setup(language="ara", toc_pages=(2, 3))
    vision = _vision(ctx, PAGE_2, PAGE_3)

    VisionTocStrategy()(ctx, [2, 3])

    assert [(i, dpi, fmt) for i, dpi, _, fmt in _pdf(ctx).renders] == [
        (2, 200, "png"),
        (3, 200, "png"),
    ]
    for page in (2, 3):
        assert ports.storage.exists(paths.step_file(SLUG, 1, "P4", f"pages/p000{page}.png"))
    assert [(c.page_index, c.prompt_name, c.media_type) for c in vision.calls] == [
        (2, "p4_toc_visual", "image/png"),
        (3, "p4_toc_visual", "image/png"),
    ]
    assert "page 2" in vision.calls[0].prompt


def test_vision_answer_becomes_p4_06_entries_with_indic_numerals() -> None:
    """Vérifie P4-06, P6-03 : la réponse de vision donne des entrées conformes, chiffres arabes-indiens convertis."""
    ctx, *_ = _setup(language="ara", toc_pages=(2, 3))
    _vision(ctx, PAGE_2, PAGE_3)

    entries = VisionTocStrategy()(ctx, [2, 3])

    assert [e.id for e in entries] == ["t001", "t002", "t003", "t004", "t005"]
    assert [
        (e.declared_page_raw, e.declared_page_system, e.declared_page_value) for e in entries[:2]
    ] == [
        ("٥", NumberingSystem.ARABIC_INDIC, 5),
        ("١٥", NumberingSystem.ARABIC_INDIC, 15),
    ]
    assert entries[2].level == 2
    assert entries[-1].declared_page_value == 180
    assert all(e.source is Provenance.EXTRACTED for e in entries)


def test_no_toc_page_means_no_vision_call() -> None:
    """Vérifie P4-05 : sans page `toc`, la stratégie visuelle ne capture rien et n'appelle pas la vision."""
    ctx, ports, _ = _setup(language="ara", toc_pages=())

    assert VisionTocStrategy()(ctx, []) == []
    assert ports.storage.list(paths.step_dir(SLUG, 1, "P4") + "pages/") == []


def test_textual_fallback_uses_the_default_visual_strategy() -> None:
    """Vérifie P4-04, P4-05 : sous le seuil textuel, la stratégie visuelle par défaut est appelée et la meilleure retenue."""
    poor = [{"title": "Chapitre", "level": 3, "declared_page_raw": "90"}]
    ctx, ports, _ = _setup(llm_entries=poor, toc_pages=(2, 3))
    vision = _vision(ctx, PAGE_2, PAGE_3)

    TocDraftStep().run(ctx)

    draft = read_model(ports.storage, paths.step_file(SLUG, 1, "P4", "draft.json"), TocDraftResult)
    assert len(vision.calls) == 2
    assert draft.strategy == "visual"
    assert set(draft.candidate_scores) == {"textual", "visual"}
