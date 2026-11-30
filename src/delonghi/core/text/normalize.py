"""Normalization for comparisons only (NFR-ML-02, NFR-ML-03).

Used by P6 (TOC matching), the P11 checks and `text_hash`. The original text is never
altered: data, display and exports keep it (NFR-ML-03); `normalize` returns a new string.

Steps: lowercase, NFC, Arabic letter unification (أ إ آ ٱ → ا, ى → ي), removal of
Arabic diacritics (U+064B–U+065F, U+0670) and tatweel (U+0640), punctuation replaced
by a space, whitespace collapsed. The Arabic rules only touch Arabic characters, so
they apply to any text without knowing its language.
"""

from __future__ import annotations

import re
import unicodedata

_ARABIC_UNIFY = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ى": "ي"})
_ARABIC_STRIP = re.compile("[ً-ٰٟـ]")
_SPACES = re.compile(r"\s+")


def _without_punctuation(text: str) -> str:
    return "".join(" " if unicodedata.category(ch).startswith("P") else ch for ch in text)


def normalize(text: str) -> str:
    """Comparison key of `text` (NFR-ML-02)."""
    value = unicodedata.normalize("NFC", text.lower())
    value = _ARABIC_STRIP.sub("", value.translate(_ARABIC_UNIFY))
    value = _without_punctuation(value)
    return _SPACES.sub(" ", value).strip()
