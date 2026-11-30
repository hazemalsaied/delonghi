"""Printed page numbers (P6-03): arabic, roman, arabic-indic and persian digits."""

from __future__ import annotations

import re

from delonghi.core.models import NumberingSystem

_ARABIC = re.compile(r"^[0-9]+$")
_ARABIC_INDIC = re.compile("^[٠-٩]+$")
_PERSIAN = re.compile("^[۰-۹]+$")
_ROMAN = re.compile(r"^(?=[MDCLXVI])M{0,3}(CM|CD|D?C{0,3})(XC|XL|L?X{0,3})(IX|IV|V?I{0,3})$")
_ROMAN_VALUES = [
    (1000, "M"),
    (900, "CM"),
    (500, "D"),
    (400, "CD"),
    (100, "C"),
    (90, "XC"),
    (50, "L"),
    (40, "XL"),
    (10, "X"),
    (9, "IX"),
    (5, "V"),
    (4, "IV"),
    (1, "I"),
]


def format_roman(n: int) -> str:
    if not 1 <= n <= 3999:
        raise ValueError(f"roman numerals cover 1 to 3999, got {n}")
    parts = []
    for value, symbol in _ROMAN_VALUES:
        count, n = divmod(n, value)
        parts.append(symbol * count)
    return "".join(parts)


def _roman_value(text: str) -> int:
    total = 0
    for value, symbol in _ROMAN_VALUES:
        while text.startswith(symbol):
            total += value
            text = text[len(symbol) :]
    return total


def _digits(text: str, zero: str) -> int:
    return int("".join(str(ord(ch) - ord(zero)) for ch in text))


def parse_page_number(raw: str) -> tuple[int | None, NumberingSystem]:
    """`(value, system)`; `(None, none)` when the text is not a page number."""
    text = raw.strip()
    if _ARABIC.match(text):
        return int(text), NumberingSystem.ARABIC
    if _ARABIC_INDIC.match(text):
        return _digits(text, "٠"), NumberingSystem.ARABIC_INDIC
    if _PERSIAN.match(text):
        return _digits(text, "۰"), NumberingSystem.PERSIAN
    if text and (text.isupper() or text.islower()) and _ROMAN.match(text.upper()):
        return _roman_value(text.upper()), NumberingSystem.ROMAN
    return None, NumberingSystem.NONE
