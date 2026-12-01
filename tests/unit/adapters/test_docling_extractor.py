"""Tests de l'adaptateur Docling (ARCH-35, ADR-027). Les tests marqués `live` sur le
corpus de référence vérifient des invariants structurels, pas une sortie figée : ce ne
sont pas des tests golden (`tests/golden/`, QA-05) au sens strict, faute de référence
versionnée à comparer, mais une intégration réelle avec le binaire `tesseract`
(P5-01, P5-07, P5-10, ADR-005, ADR-027).
"""

from __future__ import annotations

import importlib.util
import shutil

import pytest

from delonghi.adapters.local.docling_extractor import DoclingExtractor
from delonghi.core.ports import Extractor

_requires_docling = pytest.mark.skipif(
    importlib.util.find_spec("docling") is None, reason="docling is not installed"
)
_requires_tesseract = pytest.mark.skipif(
    shutil.which("tesseract") is None, reason="tesseract is not installed"
)


def test_docling_extractor_implements_the_extractor_protocol() -> None:
    """Vérifie ARCH-35 : l'adaptateur Docling implémente le port `Extractor`."""
    assert isinstance(DoclingExtractor(), Extractor)


@pytest.mark.live
@_requires_docling
def test_every_block_gets_a_stable_unique_id() -> None:
    """Vérifie P5-14 : l'extracteur réel pose un identifiant sur chaque bloc (pour retrouver
    plus tard le bloc d'appel d'une note), déterministe et unique sur tout le document."""
    from tests.fakes.pdf_builder import build_pdf

    data = build_pdf(["Premiere page.\nDeuxieme ligne.", "Seconde page."])

    pages = DoclingExtractor().extract(data, mode="auto", languages=["fra"])

    ids = [block.id for page in pages for block in page.blocks]
    assert ids
    assert all(isinstance(i, str) and i for i in ids)
    assert len(set(ids)) == len(ids)

    again = [
        block.id
        for page in DoclingExtractor().extract(data, mode="auto", languages=["fra"])
        for block in page.blocks
    ]
    assert ids == again


@pytest.mark.live
@_requires_docling
@_requires_tesseract
@pytest.mark.parametrize("pdf", ["fr-native-bookmarks.pdf", "fr-scanned.pdf"])
def test_extract_on_corpus_pdf_gives_one_page_per_pdf_page(pdf: str) -> None:
    """Vérifie P5-01, P5-03, P5-14, P5-16 : Docling réel rend une page par page du PDF, avec moteur,
    confiance, identifiants de bloc, et une structure cohérente pour les tableaux rencontrés."""
    from tests.plugins.golden import require_corpus

    data = require_corpus(pdf).read_bytes()

    pages = DoclingExtractor().extract(data, mode="auto", languages=["fra", "eng", "ara"])

    assert pages
    assert [p.index for p in pages] == list(range(1, len(pages) + 1))
    for page in pages:
        assert page.engine in {"text_layer", "tesseract"}
        assert 0.0 <= page.confidence <= 1.0
        for block in page.blocks:
            assert block.page == page.index
            assert block.id
            assert 0.0 <= block.bbox.left <= block.bbox.right <= 1.0
            assert 0.0 <= block.bbox.top <= block.bbox.bottom <= 1.0
            if block.type.value == "table":
                assert block.table_rows and block.table_cols
                assert block.table_cells
                assert all(0 <= c.row < block.table_rows for c in block.table_cells)
                assert all(0 <= c.col < block.table_cols for c in block.table_cells)


@pytest.mark.live
@_requires_docling
@_requires_tesseract
def test_off_mode_never_calls_ocr_on_a_scanned_page() -> None:
    """Vérifie P5-02 : en mode `off`, une page sans calque de texte ressort sans texte retenu."""
    from tests.plugins.golden import require_corpus

    data = require_corpus("fr-scanned.pdf").read_bytes()

    pages = DoclingExtractor().extract(data, mode="off", languages=["fra"])

    assert all(page.engine == "text_layer" for page in pages)
