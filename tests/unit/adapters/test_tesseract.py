"""Tests de l'adaptateur Tesseract (ARCH-24, ADR-025), avec un exécuteur simulé."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from delonghi.adapters.local.tesseract_ocr import TesseractOcr
from delonghi.core.errors import OcrError
from delonghi.core.ports import OcrEngine

HEADER = (
    "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext"
)
TSV = "\n".join(
    [
        HEADER,
        "1\t1\t0\t0\t0\t0\t0\t0\t600\t800\t-1\t",
        "5\t1\t1\t1\t1\t1\t10\t20\t80\t15\t96.5\tTable",
        "5\t1\t1\t1\t1\t2\t95\t20\t30\t15\t91\tdes",
        "5\t1\t1\t1\t1\t3\t130\t20\t90\t15\t88.5\tmatières",
        "5\t1\t1\t1\t2\t1\t10\t40\t70\t15\t60\tChapitre",
        "5\t1\t1\t1\t2\t2\t85\t40\t10\t15\t-1\t ",
        "5\t1\t2\t1\t1\t1\t10\t90\t10\t15\t84\t5",
    ]
)


class Runner:
    def __init__(self, stdout: str = TSV, returncode: int = 0) -> None:
        self.stdout = stdout
        self.returncode = returncode
        self.calls: list[list[str]] = []

    def __call__(self, args: list[str], image: bytes) -> tuple[int, str, str]:
        self.calls.append(args)
        return self.returncode, self.stdout, "" if self.returncode == 0 else "tesseract failed"


def test_adapter_satisfies_port() -> None:
    """Vérifie ARCH-24 : l'adaptateur Tesseract implémente `OcrEngine`."""
    assert isinstance(TesseractOcr(runner=Runner()), OcrEngine)


def test_tsv_is_parsed_into_text_words_and_confidence() -> None:
    """Vérifie ARCH-24, P1-05 : texte par lignes, mots avec boîte et confiance, confiance moyenne de la page."""
    runner = Runner()

    result = TesseractOcr(runner=runner).recognize(b"\x89PNG", languages=["fra", "eng", "ara"])

    assert result.text == "Table des matières\nChapitre\n\n5"
    assert [w.text for w in result.words] == ["Table", "des", "matières", "Chapitre", "5"]
    assert result.words[0].bbox == (10, 20, 90, 35)
    assert result.words[0].confidence == pytest.approx(0.965)
    assert result.confidence == pytest.approx((96.5 + 91 + 88.5 + 60 + 84) / 5 / 100)
    assert runner.calls[0] == [
        "tesseract",
        "stdin",
        "stdout",
        "-l",
        "fra+eng+ara",
        "--psm",
        "3",
        "tsv",
    ]


def test_empty_page_has_zero_confidence() -> None:
    """Vérifie P1-05 : une page sans mot reconnu a une confiance nulle (donc vision demandée)."""
    result = TesseractOcr(runner=Runner(stdout=HEADER + "\n")).recognize(
        b"\x89PNG", languages=["fra"]
    )
    assert (result.text, result.confidence, result.words) == ("", 0.0, [])


def test_tesseract_failure_is_typed() -> None:
    """Vérifie ARCH-24 : un échec du binaire lève une erreur typée."""
    with pytest.raises(OcrError) as excinfo:
        TesseractOcr(runner=Runner(returncode=1)).recognize(b"\x89PNG", languages=["fra"])
    assert excinfo.value.code == "OCR_FAILED"


def test_missing_binary_is_reported(tmp_path: Path) -> None:
    """Vérifie ARCH-24 : un binaire `tesseract` introuvable donne une erreur explicite."""
    with pytest.raises(OcrError, match="not found"):
        TesseractOcr(binary=str(tmp_path / "no-tesseract")).recognize(b"\x89PNG", languages=["fra"])


@pytest.mark.live
@pytest.mark.skipif(shutil.which("tesseract") is None, reason="tesseract is not installed")
@pytest.mark.parametrize(
    ("pdf", "language"), [("fr-scanned.pdf", "fra"), ("ar-scanned-no-bookmarks.pdf", "ara")]
)
def test_live_tesseract_on_corpus_page(pdf: str, language: str) -> None:
    """Vérifie ARCH-24, P1-05, QA-06 : Tesseract réel sur une page scannée du corpus, en `fra` et en `ara` (marqueur `live`)."""
    from delonghi.adapters.local.pdf_reader import Pypdfium2Reader
    from delonghi.core.steps.p1_preanalysis.descriptors import FULL_PAGE_IMAGE
    from tests.plugins.golden import require_corpus

    data = require_corpus(pdf).read_bytes()
    document = Pypdfium2Reader().open(data)
    try:
        page = next(
            i
            for i in range(10, document.page_count + 1)
            if document.image_coverage(i) >= FULL_PAGE_IMAGE
        )
        image = document.render(page, dpi=150)
    finally:
        document.close()

    result = TesseractOcr().recognize(image, languages=[language])

    assert len(result.text) > 50
    assert result.confidence > 0.3
