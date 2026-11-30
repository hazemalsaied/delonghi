"""Tests de l'étape P1 : sélection des pages, classification et pages.json (P1-01 à P1-03, P1-05, P1-06)."""

from __future__ import annotations

import json
from typing import Any

import pytest

from delonghi.core import paths
from delonghi.core.artifacts import read_model, write_json
from delonghi.core.config import load_config
from delonghi.core.container import Ports, build_ports
from delonghi.core.models import Bookmark, Diagnosis, DocType, PageDiagnosis
from delonghi.core.models.preanalysis import PageClass, PreanalysisResult
from delonghi.core.ports import OcrResult
from delonghi.core.prompts import PromptRegistry
from delonghi.core.steps.base import StepContext
from delonghi.core.steps.p1_preanalysis.step import PreanalysisStep, bookmarks_usable
from tests.fakes import (
    FakeLLMProvider,
    FakeOcrEngine,
    FakePage,
    FakePdf,
    FakePdfReader,
    FakeVisionProvider,
    fake_registry,
)

SLUG = "le-petit-prince-a71c0e94"
BODY = (
    "Il était une fois un petit prince qui habitait une planète à peine plus grande que lui. " * 3
)
TOC = "Table des matières\nChapitre I ..... 7\nChapitre II ..... 15\nChapitre III ..... 23"


def _classes(label: str, confidence: float = 0.9) -> list[dict[str, Any]]:
    return [{"label": label, "confidence": confidence, "justification": f"Looks like {label}."}]


def _batch(indices: list[int], overrides: dict[int, str] | None = None) -> str:
    overrides = overrides or {}
    return json.dumps(
        {
            "pages": [
                {"page_index": i, "classes": _classes(overrides.get(i, "body"))} for i in indices
            ]
        }
    )


def _setup(
    texts: list[str],
    *,
    llm_reply: str | list[str] | None = None,
    vision_replies: list[str] | None = None,
    bookmarks: list[Bookmark] | None = None,
    ocr: list[OcrResult] | None = None,
    config_layer: dict[str, Any] | None = None,
) -> tuple[StepContext, Ports, FakeLLMProvider, FakeVisionProvider, FakePdf]:
    pdf = FakePdf(pages=[FakePage(text=t) for t in texts])
    config = load_config(config_layer or {})
    registry = fake_registry()
    registry.register("pdf_reader", "pypdfium2", lambda ctx: FakePdfReader(pdf))
    registry.register("ocr_engine", "tesseract", lambda ctx: FakeOcrEngine(ocr or []))
    ports = build_ports(config, registry)
    light = ports.llm["light"]
    vision = ports.vision
    assert isinstance(light, FakeLLMProvider) and isinstance(vision, FakeVisionProvider)
    if llm_reply is not None:
        light.script([llm_reply] if isinstance(llm_reply, str) else llm_reply)
    vision.script(vision_replies or [])
    ports.storage.write(paths.source_pdf(SLUG), b"%PDF")
    diagnosis = Diagnosis(
        slug=SLUG,
        sha256="a" * 64,
        original_filename="x.pdf",
        file_size=4,
        page_count=len(texts),
        pages=[
            PageDiagnosis(
                index=i,
                width=595,
                height=842,
                char_count=len(t),
                alnum_count=len(t),
                has_text_layer=len(t) >= 20,
            )
            for i, t in enumerate(texts, start=1)
        ],
        text_page_ratio=1.0,
        doc_type=DocType.NATIVE,
        main_language="fra",
        bookmarks=bookmarks or [],
    )
    write_json(ports.storage, paths.step_file(SLUG, 1, "P0", "diagnosis.json"), diagnosis)
    ctx = StepContext(
        slug=SLUG,
        version=1,
        step_id="P1",
        config=config,
        ports=ports,
        prompts=PromptRegistry.from_repository(),
    )
    return ctx, ports, light, vision, pdf


def _result(ports: Ports) -> PreanalysisResult:
    return read_model(
        ports.storage, paths.step_file(SLUG, 1, "P1", "pages.json"), PreanalysisResult
    )


# --- P1-01 ---------------------------------------------------------------------------------------


@pytest.mark.parametrize(("page_count", "expected"), [(300, 15), (301, 23)])
def test_head_pages_depend_on_document_length(page_count: int, expected: int) -> None:
    """Vérifie P1-01 : n = 15 pour 300 pages, 23 pour 301 pages."""
    texts = [TOC] + [BODY] * (page_count - 1)
    ctx, ports, *_ = _setup(texts, llm_reply=_batch(list(range(1, expected + 1)), {1: "toc"}))

    PreanalysisStep().run(ctx)

    result = _result(ports)
    assert (result.head_pages, result.tail_pages) == (expected, 0)
    assert [p.index for p in result.pages] == list(range(1, expected + 1))


def test_head_pages_can_be_overridden() -> None:
    """Vérifie P1-01 : le nombre de pages analysées est surchargeable par configuration."""
    ctx, ports, *_ = _setup(
        [TOC] + [BODY] * 40,
        llm_reply=_batch([1, 2, 3, 4, 5], {1: "toc"}),
        config_layer={"steps": {"preanalysis": {"head_pages": 5}}},
    )

    PreanalysisStep().run(ctx)

    assert _result(ports).head_pages == 5


# --- P1-02 ---------------------------------------------------------------------------------------


def test_tail_not_analyzed_when_head_has_a_toc() -> None:
    """Vérifie P1-02 : une page `toc` parmi les n premières, les dernières pages ne sont pas analysées."""
    ctx, ports, *_ = _setup(
        [BODY, TOC] + [BODY] * 38, llm_reply=_batch(list(range(1, 16)), {2: "toc"})
    )

    PreanalysisStep().run(ctx)

    result = _result(ports)
    assert result.tail_pages == 0
    assert result.pages_with(PageClass.TOC) == [2]


def test_tail_analyzed_without_toc_nor_usable_bookmarks() -> None:
    """Vérifie P1-02, P1-06 : sans page `toc` en tête ni signets exploitables, les m = 8 dernières pages sont analysées par un second appel."""
    texts = [BODY] * 39 + [TOC]
    head, tail = list(range(1, 16)), list(range(33, 41))
    ctx, ports, light, *_ = _setup(texts, llm_reply=[_batch(head), _batch(tail, {40: "toc"})])

    PreanalysisStep().run(ctx)

    result = _result(ports)
    assert result.tail_pages == 8
    assert [p.index for p in result.pages] == head + tail
    assert [p.position for p in result.pages][-8:] == ["tail"] * 8
    assert result.pages_with(PageClass.TOC) == [40]
    assert len(light.calls) == 2


def test_tail_not_analyzed_with_usable_bookmarks() -> None:
    """Vérifie P1-02, P4-02 : avec des signets exploitables, les dernières pages ne sont pas analysées."""
    bookmarks = [
        Bookmark(title=f"Ch. {i}", level=1, page=p) for i, p in enumerate([3, 10, 20], start=1)
    ]
    ctx, ports, *_ = _setup([BODY] * 40, llm_reply=_batch(list(range(1, 16))), bookmarks=bookmarks)

    PreanalysisStep().run(ctx)

    assert _result(ports).tail_pages == 0


def test_toc_keyword_in_running_text_does_not_block_the_tail() -> None:
    """Vérifie P1-02 : la décision repose sur la classification, pas sur un mot-clé du texte courant."""
    texts = ["The contents of this chapter are told by the narrator. " * 3] + [BODY] * 39
    head, tail = list(range(1, 16)), list(range(33, 41))
    ctx, ports, light, *_ = _setup(texts, llm_reply=[_batch(head), _batch(tail)])

    PreanalysisStep().run(ctx)

    assert _result(ports).tail_pages == 8
    assert len(light.calls) == 2


def test_toc_found_by_vision_in_head_skips_the_tail() -> None:
    """Vérifie P1-02, P1-05 : une page de TDM scannée, classée `toc` par vision en tête, dispense d'analyser la fin."""
    texts = [BODY, ""] + [BODY] * 38
    vision_reply = json.dumps({"page_index": 2, "classes": _classes("toc")})
    head_readable = [1, *range(3, 16)]
    ctx, ports, light, vision, _ = _setup(
        texts,
        llm_reply=_batch(head_readable),
        vision_replies=[vision_reply],
        ocr=[OcrResult(text="~", confidence=0.1)],
    )

    PreanalysisStep().run(ctx)

    result = _result(ports)
    assert result.tail_pages == 0
    assert result.pages_with(PageClass.TOC) == [2]
    assert (len(light.calls), len(vision.calls)) == (1, 1)


@pytest.mark.parametrize(
    ("pages", "usable"),
    [
        ([3, 10, 20], True),
        ([3, 3, 20], True),
        ([3, 10], False),
        ([10, 3, 20], False),
        ([3, None, 20], False),
    ],
)
def test_bookmarks_usable(pages: list[int | None], usable: bool) -> None:
    """Vérifie P4-02 : au moins 3 signets dont les pages cibles sont croissantes."""
    bookmarks = [Bookmark(title="x", level=1, page=p) for p in pages]
    assert bookmarks_usable(bookmarks) is usable


# --- P1-03 ---------------------------------------------------------------------------------------


def test_each_class_has_confidence_and_justification() -> None:
    """Vérifie P1-03 : chaque page a une ou plusieurs classes, chacune avec confiance et justification."""
    reply = json.dumps(
        {
            "pages": [
                {
                    "page_index": 1,
                    "classes": [
                        {"label": "title", "confidence": 0.8, "justification": "Title and author."},
                        {
                            "label": "metadata",
                            "confidence": 0.7,
                            "justification": "Publisher line.",
                        },
                    ],
                }
            ]
        }
    )
    ctx, ports, *_ = _setup(
        [TOC], llm_reply=reply, config_layer={"steps": {"preanalysis": {"head_pages": 1}}}
    )

    PreanalysisStep().run(ctx)

    [page] = _result(ports).pages
    assert [(c.label.value, c.confidence) for c in page.classes] == [
        ("title", 0.8),
        ("metadata", 0.7),
    ]
    assert all(c.justification for c in page.classes)


def test_missing_page_in_model_output_is_invalid() -> None:
    """Vérifie P1-03, AI-04 : la sortie du modèle doit couvrir exactement les pages envoyées (contrôle dans le schéma, donc repris par la nouvelle tentative)."""
    from pydantic import ValidationError

    from delonghi.core.steps.p1_preanalysis.step import batch_schema

    schema = batch_schema([1, 2])
    assert schema.model_validate_json(_batch([2, 1]))
    with pytest.raises(ValidationError, match="expected exactly"):
        schema.model_validate_json(_batch([1]))
    with pytest.raises(ValidationError, match="expected exactly"):
        schema.model_validate_json(_batch([1, 2, 3]))

    ctx, *_ = _setup(
        [TOC, BODY],
        llm_reply=_batch([1]),
        config_layer={"steps": {"preanalysis": {"head_pages": 2}}},
    )
    with pytest.raises(ValidationError):
        PreanalysisStep().run(ctx)


# --- P1-05, P1-06 --------------------------------------------------------------------------------


def test_single_light_call_and_vision_for_unreadable_pages() -> None:
    """Vérifie P1-05, P1-06 : un seul appel au modèle léger quand la tête contient une TDM ; les pages illisibles sont classées par vision sur leur vignette."""
    texts = ["", BODY, TOC, BODY]
    ocr = [OcrResult(text="~ .", confidence=0.2)]
    vision_reply = json.dumps({"page_index": 1, "classes": _classes("cover", 0.95)})
    ctx, ports, light, vision, _ = _setup(
        texts,
        llm_reply=_batch([2, 3, 4], {3: "toc"}),
        vision_replies=[vision_reply],
        ocr=ocr,
        config_layer={"steps": {"preanalysis": {"head_pages": 4}}},
    )

    result = PreanalysisStep().run(ctx)

    pages = _result(ports).pages
    assert [(p.index, p.classified_by) for p in pages] == [
        (1, "vision"),
        (2, "light"),
        (3, "light"),
        (4, "light"),
    ]
    assert pages[0].classes[0].label is PageClass.COVER
    assert len(light.calls) == 1
    assert light.calls[0].prompt_name == "p1_preanalysis"
    assert '"index": 1' not in light.calls[0].messages[-1].content
    [vision_call] = vision.calls
    assert vision_call.page_index == 1
    assert vision_call.image == ports.storage.read(
        paths.step_file(SLUG, 1, "P1", "thumbs/p0001.webp")
    )
    assert paths.step_file(SLUG, 1, "P1", "pages.json") in result.artifacts
    assert len([a for a in result.artifacts if a.endswith(".webp")]) == 4


def test_thumbnails_written_for_every_analyzed_page() -> None:
    """Vérifie P1-07 : une vignette par page analysée, référencée dans pages.json."""
    ctx, ports, *_ = _setup(
        [TOC, BODY],
        llm_reply=_batch([1, 2], {1: "toc"}),
        config_layer={"steps": {"preanalysis": {"head_pages": 2}}},
    )

    PreanalysisStep().run(ctx)

    for page in _result(ports).pages:
        assert ports.storage.exists(page.thumbnail)
