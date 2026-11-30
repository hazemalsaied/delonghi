"""Tests des descripteurs de pages liminaires de P1 (P1-04, P1-05, P1-07, P1-08)."""

from __future__ import annotations

import pytest

from delonghi.core import paths
from delonghi.core.config import load_config
from delonghi.core.ports import OcrResult
from delonghi.core.steps.p1_preanalysis.descriptors import (
    FULL_PAGE_IMAGE,
    KEYWORDS,
    TEXT_LIMIT,
    THUMBNAIL_WIDTH,
    describe_page,
    detect_keywords,
    numbered_line_ratio,
    write_thumbnails,
)
from tests.fakes import FakeOcrEngine, FakePage, FakePdf, FakeStorage

CONFIG = load_config()
SLUG = "le-petit-prince-a71c0e94"
TOC_TEXT = "\n".join(
    [
        "TABLE DES MATIÈRES",
        "Avant-propos ........................ vii",
        "Chapitre premier ...................... 1",
        "Chapitre II ........................... 15",
        "Notes",
    ]
)


def _pdf(*pages: FakePage) -> FakePdf:
    return FakePdf(pages=list(pages))


# --- P1-04 : descripteur -------------------------------------------------------------------------


def test_descriptor_from_text_layer() -> None:
    """Vérifie P1-04 : texte tronqué à 800 caractères, nombre de mots, image pleine page, lignes numérotées, mots-clés."""
    long_text = "mot " * 400  # 1 600 caractères, 400 mots
    pdf = _pdf(FakePage(text=long_text, image_coverage=0.1))

    descriptor = describe_page(pdf, 1, has_text_layer=True, ocr=FakeOcrEngine(), config=CONFIG)

    assert descriptor.index == 1
    assert descriptor.source == "text_layer"
    assert len(descriptor.text) == TEXT_LIMIT == 800
    assert descriptor.word_count == 400
    assert descriptor.full_page_image is False
    assert descriptor.numbered_line_ratio == 0.0
    assert descriptor.keywords == []
    assert descriptor.ocr_confidence is None and descriptor.needs_vision is False


def test_full_page_image_is_detected() -> None:
    """Vérifie P1-04 : une image couvrant presque toute la page est signalée."""
    pdf = _pdf(
        FakePage(text="x" * 30, image_coverage=FULL_PAGE_IMAGE),
        FakePage(text="x" * 30, image_coverage=0.5),
    )

    first = describe_page(pdf, 1, has_text_layer=True, ocr=FakeOcrEngine(), config=CONFIG)
    second = describe_page(pdf, 2, has_text_layer=True, ocr=FakeOcrEngine(), config=CONFIG)

    assert (first.full_page_image, second.full_page_image) == (True, False)


def test_numbered_line_ratio_counts_every_numeral_system() -> None:
    """Vérifie P1-04, P6-03 : proportion de lignes terminées par un numéro (arabe, romain, indien, avec pointillés)."""
    assert numbered_line_ratio(TOC_TEXT) == pytest.approx(3 / 5)
    assert numbered_line_ratio("الفصل الأول ..... ٧\nالفصل الثاني ۱۵\nمقدمة") == pytest.approx(
        2 / 3, abs=1e-4
    )
    assert numbered_line_ratio("") == 0.0
    assert numbered_line_ratio("Il avait 6 ans.\nEn 1943") == pytest.approx(1 / 2)


def test_roman_numerals_need_leaders() -> None:
    """Vérifie P1-04 : un mot qui ressemble à un chiffre romain (`dix`, `mi`, `I`) ne compte pas sans pointillés."""
    assert numbered_line_ratio("Il en avait dix\nà mi\nand so did I") == 0.0
    assert numbered_line_ratio("Préface ....... xi\nIntroduction\t\tXV\nAnnexe     iv") == 1.0


# --- P1-08 : mots-clés ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "keyword"),
    [
        ("ISBN 978-2-07-061275-8", "isbn"),
        ("Table des matières", "table des matières"),
        ("SOMMAIRE", "sommaire"),
        ("Contents", "contents"),
        ("Table of Contents", "table of contents"),
        ("الفهرس", "الفهرس"),
        ("المحتويات", "المحتويات"),
        ("فِهْرِسُ المُحْتَوَيَات", "فهرس المحتويات"),
        ("© Gallimard, 1946", "©"),
        ("Dépôt légal : avril 1946", "dépôt légal"),
        ("ISBN978-2-07-061275-8", "isbn"),
        ("انظر والفهرس في آخر الكتاب", "الفهرس"),
        ("بالمحتويات", "المحتويات"),
    ],
)
def test_each_keyword_is_detected(text: str, keyword: str) -> None:
    """Vérifie P1-08 : chaque mot-clé minimal est détecté, y compris en arabe (avec diacritiques)."""
    assert keyword in detect_keywords(text)


def test_keywords_list_covers_p1_08() -> None:
    """Vérifie P1-08 : la liste contient au minimum les dix mots-clés de la spec."""
    required = {
        "isbn",
        "table des matières",
        "sommaire",
        "contents",
        "table of contents",
        "الفهرس",
        "المحتويات",
        "فهرس المحتويات",
        "©",
        "dépôt légal",
    }
    assert required <= set(KEYWORDS)


def test_keywords_need_word_boundaries() -> None:
    """Vérifie P1-08 : un mot-clé n'est pas détecté au milieu d'un autre mot."""
    assert "contents" not in detect_keywords("discontentsment")
    assert detect_keywords("Rien à signaler") == []


# --- P1-05 : OCR basse résolution ----------------------------------------------------------------


def test_page_without_text_layer_uses_low_resolution_ocr() -> None:
    """Vérifie P1-05 : une page sans couche texte est océrisée à 150 dpi, dans les langues configurées."""
    ocr = FakeOcrEngine([OcrResult(text="Table des matières\nI ..... 5", confidence=0.91)])
    pdf = _pdf(FakePage(text="", image_coverage=1.0))

    descriptor = describe_page(pdf, 1, has_text_layer=False, ocr=ocr, config=CONFIG)

    assert descriptor.source == "ocr"
    assert descriptor.ocr_confidence == 0.91
    assert descriptor.needs_vision is False
    assert "table des matières" in descriptor.keywords
    assert pdf.renders == [(1, 150, None, "png")]
    assert ocr.calls == [["fra", "eng", "ara"]]


def test_low_confidence_ocr_requests_vision() -> None:
    """Vérifie P1-05 : sous le seuil de confiance configuré, la page doit être classée par vision."""
    config = load_config({"steps": {"preanalysis": {"lowres_ocr_min_confidence": 0.6}}})
    ocr = FakeOcrEngine([OcrResult(text="~~ ..", confidence=0.42)])

    descriptor = describe_page(
        _pdf(FakePage(text="")), 1, has_text_layer=False, ocr=ocr, config=config
    )

    assert descriptor.needs_vision is True


# --- P1-07 : vignettes ---------------------------------------------------------------------------


def test_thumbnails_are_webp_300px_wide() -> None:
    """Vérifie P1-07, NAM-10 : une vignette WebP de 300 px de large par page analysée, sous `01_preanalysis/thumbs/`."""
    pdf = _pdf(FakePage(), FakePage(), FakePage())
    storage = FakeStorage()

    written = write_thumbnails(pdf, [1, 3], storage=storage, slug=SLUG, version=1)

    assert THUMBNAIL_WIDTH == 300
    assert written == [
        paths.step_file(SLUG, 1, "P1", "thumbs/p0001.webp"),
        paths.step_file(SLUG, 1, "P1", "thumbs/p0003.webp"),
    ]
    assert pdf.renders == [(1, None, 300, "webp"), (3, None, 300, "webp")]
    assert storage.read(written[0]).startswith(b"RIFF")
