"""Main language detection on a sample of text (P0-05, ADR-024).

Heuristic, without dependency: Arabic script share first, then French and English
function words. Returns `und` when the sample is too short or ambiguous.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

MIN_LETTERS = 200
MIN_FUNCTION_WORDS = 10
ARABIC_SHARE = 0.5
DOMINANCE = 0.65

_ARABIC = re.compile("[؀-ۿݐ-ݿﭐ-﷿ﹰ-﻿]")
_WORD = re.compile(r"[a-zà-öø-ÿœæ]+")
FRENCH = frozenset(
    [
        "le",
        "la",
        "les",
        "de",
        "des",
        "du",
        "et",
        "en",
        "un",
        "une",
        "est",
        "que",
        "qui",
        "dans",
        "pour",
        "pas",
        "sur",
        "au",
        "aux",
        "ce",
        "cette",
        "il",
        "elle",
        "nous",
        "vous",
        "ils",
        "elles",
        "sont",
        "par",
        "plus",
        "avec",
        "son",
        "sa",
        "ses",
        "ne",
        "se",
        "qu",
        "où",
        "mais",
        "comme",
        "été",
        "être",
    ]
)
ENGLISH = frozenset(
    [
        "the",
        "of",
        "and",
        "to",
        "in",
        "is",
        "that",
        "it",
        "for",
        "was",
        "on",
        "as",
        "with",
        "by",
        "be",
        "this",
        "which",
        "at",
        "from",
        "his",
        "are",
        "an",
        "not",
        "or",
        "have",
        "had",
        "but",
        "were",
        "they",
        "their",
        "you",
        "he",
        "she",
        "we",
        "been",
        "has",
        "would",
        "there",
    ]
)


def detect_language(texts: Iterable[str]) -> str:
    """`fra`, `eng`, `ara` or `und`."""
    text = "\n".join(texts)
    letters = sum(ch.isalpha() for ch in text)
    if letters < MIN_LETTERS:
        return "und"
    if len(_ARABIC.findall(text)) / letters >= ARABIC_SHARE:
        return "ara"
    words = _WORD.findall(text.lower())
    french = sum(word in FRENCH for word in words)
    english = sum(word in ENGLISH for word in words)
    if french + english < MIN_FUNCTION_WORDS:
        return "und"
    share = french / (french + english)
    if share >= DOMINANCE:
        return "fra"
    if share <= 1 - DOMINANCE:
        return "eng"
    return "und"
