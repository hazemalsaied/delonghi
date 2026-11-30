"""Supported languages (NFR-ML-01): ISO 639-3 in data, ISO 639-1 in `xml:lang`."""

from __future__ import annotations

from delonghi.core.errors import UnsupportedLanguageError

SUPPORTED_LANGUAGES: tuple[str, ...] = ("fra", "eng", "ara")
UNDETERMINED = "und"
_TO_639_1 = {"fra": "fr", "eng": "en", "ara": "ar", UNDETERMINED: UNDETERMINED}
_TO_639_3 = {two: three for three, two in _TO_639_1.items()}


def to_iso639_1(code: str) -> str:
    try:
        return _TO_639_1[code]
    except KeyError:
        raise UnsupportedLanguageError(f"unsupported language: {code!r}") from None


def to_iso639_3(code: str) -> str:
    try:
        return _TO_639_3[code]
    except KeyError:
        raise UnsupportedLanguageError(f"unsupported language: {code!r}") from None
