"""Tests de l'étape P5 — extraction du contenu avec Docling et Tesseract
(P5-01 à P5-07, P5-10)."""

from __future__ import annotations

from typing import Any

import pytest

from delonghi.core import paths
from delonghi.core.artifacts import read_jsonl, read_model, write_json
from delonghi.core.config import load_config
from delonghi.core.container import Ports, build_ports
from delonghi.core.models import (
    BoundingBox,
    Diagnosis,
    DoclingExtraction,
    DocType,
    ExtractedBlock,
    ExtractedPage,
    NumberingSystem,
    PageDiagnosis,
    PageText,
    StepStatus,
)
from delonghi.core.steps.base import StepContext
from delonghi.core.steps.p5_extract import ExtractStep
from tests.fakes import FakeExtractor, FakePdf, FakePdfReader, fake_registry

SLUG = "le-petit-prince-a71c0e94"
HEADER_BOX = BoundingBox(left=0.1, top=0.02, right=0.9, bottom=0.06)
FOOTER_BOX = BoundingBox(left=0.1, top=0.94, right=0.9, bottom=0.98)
BODY_BOX = BoundingBox(left=0.1, top=0.3, right=0.9, bottom=0.6)


def _block(
    text: str,
    bbox: BoundingBox,
    *,
    page: int = 1,
    type: str = "paragraph",
    level: int | None = None,
) -> ExtractedBlock:
    return ExtractedBlock.model_validate(
        {"type": type, "level": level, "text": text, "page": page, "bbox": bbox}
    )


def _setup(
    pages: list[ExtractedPage],
    *,
    config_layer: dict[str, Any] | None = None,
    main_language: str = "fra",
    pdf: FakePdf | None = None,
) -> tuple[StepContext, Ports, FakeExtractor]:
    """Le monde de P5. `pdf` sert au découpage d'ARCH-43 : P5 prend le nombre de pages du
    PDF, donc un faux d'une page pour un document de 320 serait un monde incohérent."""
    extractor = FakeExtractor(pages)
    registry = fake_registry()
    registry.register("extractor", "docling", lambda ctx: extractor)
    if pdf is not None:
        registry.register("pdf_reader", "pypdfium2", lambda ctx: FakePdfReader(pdf))
    config = load_config(config_layer or {})
    ports = build_ports(config, registry)
    ports.storage.write(paths.source_pdf(SLUG), b"%PDF-1.7 fake content")
    diagnosis = Diagnosis(
        slug=SLUG,
        sha256="a" * 64,
        original_filename="x.pdf",
        file_size=4,
        page_count=len(pages),
        pages=[
            PageDiagnosis(
                index=p.index,
                width=595,
                height=842,
                char_count=40,
                alnum_count=40,
                has_text_layer=True,
            )
            for p in pages
        ],
        text_page_ratio=1.0,
        doc_type=DocType.NATIVE,
        main_language=main_language,
    )
    write_json(ports.storage, paths.step_file(SLUG, 1, "P0", "diagnosis.json"), diagnosis)
    ctx = StepContext(slug=SLUG, version=1, step_id="P5", config=config, ports=ports, prompts=None)
    return ctx, ports, extractor


def _docling(ports: Ports) -> DoclingExtraction:
    path = paths.step_file(SLUG, 1, "P5", "docling.json")
    return read_model(ports.storage, path, DoclingExtraction)


def _pages_jsonl(ports: Ports) -> list[PageText]:
    path = paths.step_file(SLUG, 1, "P5", "pages.jsonl")
    return read_jsonl(ports.storage, path, PageText)


def _page(
    index: int, *, engine: str = "text_layer", confidence: float = 1.0, **kw: Any
) -> ExtractedPage:
    blocks = kw.pop("blocks", [_block(f"Corps de la page {index}.", BODY_BOX, page=index)])
    return ExtractedPage(index=index, blocks=blocks, engine=engine, confidence=confidence)


# --- P5-01, P5-02 ----------------------------------------------------------------------------------


@pytest.mark.parametrize("mode", ["auto", "force", "off"])
def test_ocr_mode_is_forwarded_to_the_extractor(mode: str) -> None:
    """Vérifie P5-02 : le mode OCR configuré (`auto`, `force`, `off`) est transmis à l'extracteur."""
    ctx, _ports, extractor = _setup(
        [_page(1)], config_layer={"steps": {"extract": {"ocr": {"mode": mode}}}}
    )

    ExtractStep().run(ctx)

    assert len(extractor.calls) == 1
    _, used_mode, _ = extractor.calls[0]
    assert used_mode == mode


def test_source_pdf_bytes_and_languages_are_passed_to_the_extractor() -> None:
    """Vérifie P5-01 : l'extracteur reçoit le PDF source et les langues de Tesseract (fra, eng, ara)."""
    ctx, ports, extractor = _setup([_page(1)])

    ExtractStep().run(ctx)

    data, _, languages = extractor.calls[0]
    assert data == ports.storage.read(paths.source_pdf(SLUG))
    assert set(languages) == {"fra", "eng", "ara"}


def test_default_ocr_mode_is_auto() -> None:
    """Vérifie P5-02 : le mode OCR par défaut est `auto`."""
    ctx, _, extractor = _setup([_page(1)])

    ExtractStep().run(ctx)

    assert extractor.calls[0][1] == "auto"


# --- P5-03 ------------------------------------------------------------------------------------------


def test_every_block_keeps_its_type_level_text_page_and_bbox() -> None:
    """Vérifie P5-03 : chaque bloc conserve son type (avec niveau pour un titre), son texte, sa page et sa boîte englobante."""
    page = _page(
        1,
        blocks=[
            _block("Chapitre premier", BODY_BOX, page=1, type="title", level=1),
            _block("Il était une fois...", BODY_BOX, page=1, type="paragraph"),
            _block("- un point\n- un autre point", BODY_BOX, page=1, type="list"),
            _block("Légende de la figure", BODY_BOX, page=1, type="caption"),
            _block("1. Une note de bas de page.", BODY_BOX, page=1, type="footnote"),
        ],
    )
    ctx, ports, _extractor = _setup([page])

    ExtractStep().run(ctx)

    [stored] = _docling(ports).pages
    assert [(b.type.value, b.level, b.text, b.page, b.bbox) for b in stored.blocks] == [
        (b.type.value, b.level, b.text, b.page, b.bbox) for b in page.blocks
    ]


def test_docling_json_keeps_pages_in_order() -> None:
    """Vérifie P5-03 : `docling.json` conserve une entrée par page, dans l'ordre des pages."""
    pages = [_page(i) for i in (1, 2, 3)]
    ctx, ports, _extractor = _setup(pages)

    ExtractStep().run(ctx)

    assert [p.index for p in _docling(ports).pages] == [1, 2, 3]


# --- P5-04 : en-têtes et pieds de page répétés ------------------------------------------------------


def test_repeated_header_is_removed_from_the_pages_jsonl_flow() -> None:
    """Vérifie P5-04 : un en-tête identique répété sur chaque page est retiré du flux de `pages.jsonl`."""
    pages = [
        _page(
            i,
            blocks=[
                _block("Le Petit Prince", HEADER_BOX, page=i, type="title"),
                _block(f"Corps de la page {i}.", BODY_BOX, page=i),
            ],
        )
        for i in (1, 2, 3, 4)
    ]
    ctx, ports, _extractor = _setup(pages)

    ExtractStep().run(ctx)

    for entry in _pages_jsonl(ports):
        assert "Le Petit Prince" not in entry.text
        assert f"Corps de la page {entry.index}." in entry.text


def test_header_footer_removal_can_be_disabled_by_configuration() -> None:
    """Vérifie P5-04 : `remove_headers_footers: false` conserve les en-têtes et pieds de page dans le flux."""
    pages = [
        _page(
            i,
            blocks=[
                _block("Le Petit Prince", HEADER_BOX, page=i, type="title"),
                _block(f"Corps de la page {i}.", BODY_BOX, page=i),
            ],
        )
        for i in (1, 2, 3, 4)
    ]
    ctx, ports, _extractor = _setup(
        pages, config_layer={"steps": {"extract": {"remove_headers_footers": False}}}
    )

    ExtractStep().run(ctx)

    assert all("Le Petit Prince" in entry.text for entry in _pages_jsonl(ports))


# --- P5-05 : numéros de page imprimés ----------------------------------------------------------------


def test_printed_page_numbers_are_kept_with_their_system() -> None:
    """Vérifie P5-05 : les numéros de page imprimés (arabe, romain) sont conservés avec leur système et leur valeur."""
    pages = [
        _page(
            1,
            blocks=[
                _block("Avant-propos", BODY_BOX, page=1),
                _block("vii", HEADER_BOX, page=1),
            ],
        ),
        _page(
            2,
            blocks=[
                _block("Corps de la page 2.", BODY_BOX, page=2),
                _block("12", FOOTER_BOX, page=2),
            ],
        ),
    ]
    ctx, ports, _extractor = _setup(pages)

    ExtractStep().run(ctx)

    [first, second] = _pages_jsonl(ports)
    assert (first.printed_page_raw, first.printed_page_system, first.printed_page_value) == (
        "vii",
        NumberingSystem.ROMAN,
        7,
    )
    assert (second.printed_page_raw, second.printed_page_system, second.printed_page_value) == (
        "12",
        NumberingSystem.ARABIC,
        12,
    )


def test_page_without_a_printed_number_has_none_values() -> None:
    """Vérifie P5-05 : sans numéro de page imprimé détecté, les champs valent `None` et le système `none`."""
    ctx, ports, _extractor = _setup([_page(1)])

    ExtractStep().run(ctx)

    [entry] = _pages_jsonl(ports)
    assert (entry.printed_page_raw, entry.printed_page_value) == (None, None)
    assert entry.printed_page_system is NumberingSystem.NONE


# --- P5-06 : recollage et NFC -------------------------------------------------------------------------


def test_pages_jsonl_text_is_dehyphenated_and_nfc_normalized() -> None:
    """Vérifie P5-06 : le texte de `pages.jsonl` recolle les mots coupés et est normalisé en NFC."""
    decomposed = "démo-\ncratie"  # "é" décomposé (NFD), mot coupé en fin de ligne
    page = _page(1, blocks=[_block(decomposed, BODY_BOX, page=1)])
    ctx, ports, _extractor = _setup([page])

    ExtractStep().run(ctx)

    [entry] = _pages_jsonl(ports)
    assert "démocratie" in entry.text
    assert "-\n" not in entry.text


# --- P5-07, P5-10 : confiance et moteur par page -------------------------------------------------------


def test_each_page_keeps_its_engine_and_confidence() -> None:
    """Vérifie P5-07, P5-10 : chaque page de `pages.jsonl` indique le moteur retenu et sa confiance."""
    pages = [
        _page(1, engine="text_layer", confidence=1.0),
        _page(2, engine="tesseract", confidence=0.82),
    ]
    ctx, ports, _extractor = _setup(pages)

    ExtractStep().run(ctx)

    [first, second] = _pages_jsonl(ports)
    assert (first.engine, first.confidence) == ("text_layer", 1.0)
    assert (second.engine, second.confidence) == ("tesseract", 0.82)


# --- artefacts et résultat --------------------------------------------------------------------------


def test_step_writes_docling_json_and_pages_jsonl() -> None:
    """Vérifie P5-01 : l'étape écrit `05_extract/docling.json` et `05_extract/pages.jsonl`."""
    ctx, ports, _extractor = _setup([_page(1), _page(2)])

    result = ExtractStep().run(ctx)

    docling_path = paths.step_file(SLUG, 1, "P5", "docling.json")
    pages_path = paths.step_file(SLUG, 1, "P5", "pages.jsonl")
    assert result.status is StepStatus.DONE
    assert set(result.artifacts) == {docling_path, pages_path}
    assert ports.storage.exists(docling_path) and ports.storage.exists(pages_path)
