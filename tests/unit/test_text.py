"""Tests de la normalisation pour comparaison, des numéros de page et des codes de langue."""

from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st

from delonghi.core.errors import UnsupportedLanguageError
from delonghi.core.models import NumberingSystem
from delonghi.core.text.languages import SUPPORTED_LANGUAGES, to_iso639_1, to_iso639_3
from delonghi.core.text.normalize import normalize
from delonghi.core.text.numerals import format_roman, parse_page_number

# --- NFR-ML-02 : normalisation ---------------------------------------------------------------------


def test_nfc_lowercase_spaces_and_punctuation() -> None:
    """Vérifie NFR-ML-02 : NFC, minuscules, réduction des espaces et retrait de la ponctuation."""
    decomposed = "Étude"  # É en forme décomposée
    assert (
        normalize(f"  {decomposed}  sur   L'Être, le Néant !\n(1943)  ")
        == "étude sur l être le néant 1943"
    )


def test_arabic_letters_are_unified() -> None:
    """Vérifie NFR-ML-02 : unification أ إ آ ٱ → ا et ى → ي."""
    assert normalize("أ إ آ ٱ") == "ا ا ا ا"
    assert normalize("على مستوى") == "علي مستوي"


def test_arabic_diacritics_and_tatweel_are_removed() -> None:
    """Vérifie NFR-ML-02 : retrait des diacritiques U+064B à U+065F et U+0670, et du tatwīl U+0640."""
    with_marks = "الْحُرِّيَّةُ" + "ٰ" + " والـــدولة"
    assert normalize(with_marks) == "الحرية والدولة"
    for code in [*range(0x064B, 0x0660), 0x0670, 0x0640]:
        assert normalize("ب" + chr(code) + "ت") == "بت", hex(code)


def test_arabic_punctuation_is_removed() -> None:
    """Vérifie NFR-ML-02 : la ponctuation arabe (، ؛ ؟) est retirée comme la latine."""
    assert normalize("الحرية، والدولة؟ نعم؛") == "الحرية والدولة نعم"


def test_same_title_written_differently_normalizes_identically() -> None:
    """Vérifie NFR-ML-02 : deux graphies d'un même titre de TDM donnent la même clé de comparaison."""
    assert normalize("الفَصْلُ الأوَّل : إلى القارئ") == normalize("الفصل الاول إلي القارئ")
    assert normalize("Chapitre I. — L'enfance") == normalize("chapitre i l enfance")


# --- NFR-ML-03 : le texte original n'est pas altéré ----------------------------------------------


def test_original_text_is_never_modified() -> None:
    """Vérifie NFR-ML-03 : la normalisation renvoie une nouvelle valeur et ne touche pas l'original (test documentaire : `str` est immuable)."""
    original = "Le  Petit Prince, chapitre XIV — الفَصْلُ"
    snapshot = str(original)
    entries = [original]

    key = normalize(entries[0])

    assert entries == [snapshot]
    assert key != original


@given(st.text(max_size=200))
def test_normalize_is_idempotent(text: str) -> None:
    """Vérifie NFR-ML-02 : normaliser deux fois ne change plus rien."""
    once = normalize(text)
    assert normalize(once) == once
    assert once == once.strip()
    assert "  " not in once


# --- P6-03 : numéros de page ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("xiv", (14, NumberingSystem.ROMAN)),
        ("XIV", (14, NumberingSystem.ROMAN)),
        ("٤٥", (45, NumberingSystem.ARABIC_INDIC)),
        ("۴۵", (45, NumberingSystem.PERSIAN)),
        ("45", (45, NumberingSystem.ARABIC)),
        ("—", (None, NumberingSystem.NONE)),
        (" 7 ", (7, NumberingSystem.ARABIC)),
        ("", (None, NumberingSystem.NONE)),
        ("iiii", (None, NumberingSystem.NONE)),
        ("4٥", (None, NumberingSystem.NONE)),
        ("12a", (None, NumberingSystem.NONE)),
        ("MMMCMXCIX", (3999, NumberingSystem.ROMAN)),
        ("Xiv", (None, NumberingSystem.NONE)),
    ],
)
def test_parse_page_number(raw: str, expected: tuple[int | None, NumberingSystem]) -> None:
    """Vérifie P6-03 : conversion des numéros arabes, romains (majuscules et minuscules), indiens et persans."""
    assert parse_page_number(raw) == expected


@given(st.integers(min_value=1, max_value=3999))
def test_roman_round_trip(n: int) -> None:
    """Vérifie P6-03 : `parse(format_roman(n)) == n` pour 1 ≤ n ≤ 3999, en majuscules comme en minuscules."""
    roman = format_roman(n)
    assert parse_page_number(roman) == (n, NumberingSystem.ROMAN)
    assert parse_page_number(roman.lower()) == (n, NumberingSystem.ROMAN)


@pytest.mark.parametrize("n", [0, -1, 4000])
def test_format_roman_bounds(n: int) -> None:
    """Vérifie P6-03 : les chiffres romains couvrent 1 à 3999."""
    with pytest.raises(ValueError):
        format_roman(n)


# --- NFR-ML-01 : codes de langue ------------------------------------------------------------------


@pytest.mark.parametrize(("three", "two"), [("fra", "fr"), ("eng", "en"), ("ara", "ar")])
def test_language_code_mapping(three: str, two: str) -> None:
    """Vérifie NFR-ML-01 : correspondance des codes ISO 639-3 et ISO 639-1 (`xml:lang`)."""
    assert to_iso639_1(three) == two
    assert to_iso639_3(two) == three
    assert three in SUPPORTED_LANGUAGES


def test_undetermined_and_unknown_languages() -> None:
    """Vérifie NFR-ML-01 : `und` est conservé ; une langue non prise en charge est refusée."""
    assert to_iso639_1("und") == "und"
    with pytest.raises(UnsupportedLanguageError) as excinfo:
        to_iso639_1("deu")
    assert excinfo.value.code == "UNSUPPORTED_LANGUAGE"
    with pytest.raises(ValueError):
        to_iso639_3("de")
