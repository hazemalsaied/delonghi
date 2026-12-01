"""CER and WER for the OCR benchmark (QA-08), on normalized text (NFR-ML-02).

Both metrics compare `reference` and `hypothesis` after `delonghi.core.text.normalize`
(lowercase, NFC, Arabic letter unification and diacritic removal, punctuation and
whitespace collapsed): an OCR mistake that normalization would already erase (case,
diacritics) should not count against the engine, consistent with how the rest of the
pipeline compares text (P6, P11).
"""

from __future__ import annotations

from collections.abc import Sequence

from delonghi.core.text.normalize import normalize


def _edit_distance[T](a: Sequence[T], b: Sequence[T]) -> int:
    """Levenshtein distance (insertions, deletions, substitutions), unit cost."""
    if not a:
        return len(b)
    if not b:
        return len(a)
    previous = list(range(len(b) + 1))
    for i, x in enumerate(a, start=1):
        current = [i] + [0] * len(b)
        for j, y in enumerate(b, start=1):
            if x == y:
                current[j] = previous[j - 1]
            else:
                current[j] = 1 + min(previous[j], current[j - 1], previous[j - 1])
        previous = current
    return previous[-1]


def cer(reference: str, hypothesis: str) -> float:
    """Character error rate: edit distance over the reference's character count."""
    ref, hyp = normalize(reference), normalize(hypothesis)
    if not ref:
        return 0.0 if not hyp else 1.0
    return _edit_distance(ref, hyp) / len(ref)


def wer(reference: str, hypothesis: str) -> float:
    """Word error rate: edit distance over the reference's word count."""
    ref_words, hyp_words = normalize(reference).split(), normalize(hypothesis).split()
    if not ref_words:
        return 0.0 if not hyp_words else 1.0
    return _edit_distance(ref_words, hyp_words) / len(ref_words)
