"""Tests de la détection et de la validation des ISBN (P3-03)."""

from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st

from delonghi.core.isbn import find_isbns, is_valid, to_isbn13


@pytest.mark.parametrize(
    "value",
    [
        "978-2-07-061275-8",
        "9782070612758",
        "2-07-061275-9",
        "0-306-40615-2",
        "0 8044 2957 X",
        "080442957x",
    ],
)
def test_valid_isbns_are_accepted(value: str) -> None:
    """Vérifie P3-03 : ISBN-10 et ISBN-13 valides (tirets, espaces, X final)."""
    assert is_valid(value)


@pytest.mark.parametrize(
    "value", ["978-2-07-061275-9", "2-07-061275-1", "123456789", "X123456789", "9772070612758"]
)
def test_invalid_isbns_are_rejected(value: str) -> None:
    """Vérifie P3-03 : une clé de contrôle fausse, une longueur ou un préfixe invalides sont rejetés."""
    assert not is_valid(value)


def test_isbns_found_in_text_and_normalized() -> None:
    """Vérifie P3-03 : détection par expression régulière, ISBN invalides écartés, forme ISBN-13 sans doublon."""
    text = (
        "ISBN 978-2-07-061275-8 (broché)\n"
        "ISBN 2-07-061275-9\n"  # même livre en ISBN-10
        "Faux : ISBN 978-2-07-061275-9\n"
        "Tél. 01 45 44 39 19 — imprimé en 2015"
    )
    assert find_isbns(text) == ["9782070612758"]


def test_arabic_indic_digits_are_read() -> None:
    """Vérifie P3-03, NFR-ML-02 : un ISBN en chiffres arabes-indiens est reconnu."""
    assert find_isbns("ردمك ٩٧٨-٢-٠٧-٠٦١٢٧٥-٨") == ["9782070612758"]


def test_isbn10_to_isbn13() -> None:
    """Vérifie P3-03 : conversion d'un ISBN-10 en ISBN-13."""
    assert to_isbn13("0-306-40615-2") == "9780306406157"


@given(st.integers(min_value=0, max_value=10**12 - 1))
def test_every_isbn13_built_with_its_check_digit_is_valid(body: int) -> None:
    """Vérifie P3-03 : propriété — tout ISBN-13 construit avec sa clé est accepté, une clé modifiée est refusée."""
    core = "978" + f"{body:09d}"[-9:]
    check = (10 - sum((1 if i % 2 == 0 else 3) * int(c) for i, c in enumerate(core)) % 10) % 10
    assert is_valid(core + str(check))
    assert not is_valid(core + str((check + 1) % 10))
