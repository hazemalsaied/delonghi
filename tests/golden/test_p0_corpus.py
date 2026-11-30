"""Golden : diagnostic P0 de chaque PDF du corpus de référence (QA-04, QA-05)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from delonghi.adapters.local.pdf_reader import Pypdfium2Reader
from delonghi.core.models import Diagnosis
from delonghi.core.steps.p0_ingest import diagnose
from tests.plugins.golden import Golden, require_corpus

CORPUS = [
    "fr-native-bookmarks.pdf",
    "en-native-no-bookmarks.pdf",
    "fr-scanned.pdf",
    "ar-scanned-no-bookmarks.pdf",
    "fr-toc-at-end.pdf",
    "roman-numerals-offset.pdf",
    "article-short.pdf",
]

# Type et langue attendus d'après tests/corpus/README.md (critère d'acceptation de P0).
OPEN_P0_07 = (
    "P0-07 ne compte que la présence d'une couche texte : un scan océrisé est `native`, "
    "et des pages blanches ou une couverture née numérique déplacent les seuils (à trancher)"
)
EXPECTED = [
    pytest.param("fr-native-bookmarks.pdf", "native", "fra", id="fr-native-bookmarks"),
    pytest.param(
        "en-native-no-bookmarks.pdf",
        "native",
        "eng",
        id="en-native-no-bookmarks",
        marks=pytest.mark.xfail(
            reason=f"scan océrisé avec pages blanches (84 %) — {OPEN_P0_07}", strict=True
        ),
    ),
    pytest.param(
        "fr-scanned.pdf",
        "scanned",
        "fra",
        id="fr-scanned",
        marks=pytest.mark.xfail(
            reason=f"couche OCR sur toutes les pages — {OPEN_P0_07}", strict=True
        ),
    ),
    pytest.param(
        "ar-scanned-no-bookmarks.pdf",
        "scanned",
        "ara",
        id="ar-scanned-no-bookmarks",
        marks=pytest.mark.xfail(
            reason=f"pages liminaires numériques puis scans (14 %) — {OPEN_P0_07}", strict=True
        ),
    ),
    pytest.param("fr-toc-at-end.pdf", "native", "fra", id="fr-toc-at-end"),
]


def _diagnosis(name: str) -> tuple[Path, Diagnosis]:
    path = require_corpus(name)
    data = path.read_bytes()
    document = Pypdfium2Reader().open(data)
    try:
        return path, diagnose(
            document,
            slug="corpus-00000000",
            sha256=hashlib.sha256(data).hexdigest(),
            original_filename=name,
            file_size=len(data),
        )
    finally:
        document.close()


@pytest.mark.parametrize("name", CORPUS)
def test_p0_diagnosis_matches_golden(name: str, golden: Golden) -> None:
    """Vérifie P0-03, P0-04, QA-05 : le diagnostic de chaque PDF du corpus est égal à sa version attendue."""
    path, diagnosis = _diagnosis(name)
    payload = json.dumps(diagnosis.model_dump(mode="json"), ensure_ascii=False, indent=2) + "\n"
    golden.check(f"p0/{path.stem}.json", payload)


@pytest.mark.parametrize(("name", "doc_type", "language"), EXPECTED)
def test_p0_type_and_language_on_corpus(name: str, doc_type: str, language: str) -> None:
    """Vérifie P0-05, P0-07 : type natif / scanné / mixte et langue principale corrects sur le corpus."""
    _, diagnosis = _diagnosis(name)
    assert (diagnosis.doc_type.value, diagnosis.main_language) == (doc_type, language)
