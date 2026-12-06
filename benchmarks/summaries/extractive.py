"""A minimal TextRank extractive summarizer — the extractive baseline QA-09 compares
the LLM judge's scores against. Pure Python, no embeddings or external dependency
(the main pipeline's GEN-01 forbids embeddings/indexes in the delivered product, not
in this side benchmark's own comparison baseline — see `README.md`): sentences are
scored by mutual word-overlap similarity and a power-iteration PageRank, and the
top-`sentence_count` are returned in their original order, for readability.
"""

from __future__ import annotations

import math
import re
from collections.abc import Sequence

_SENTENCE_END = re.compile(r"(?<=[.!?؟۔])\s+")
_WORD = re.compile(r"\w+", re.UNICODE)

DEFAULT_SENTENCE_COUNT = 3


def split_sentences(text: str) -> list[str]:
    return [s.strip() for s in _SENTENCE_END.split(text) if s.strip()]


def _words(sentence: str) -> set[str]:
    return {w.lower() for w in _WORD.findall(sentence)}


def _similarity(a: set[str], b: set[str]) -> float:
    """Classic TextRank sentence similarity: shared words over the sum of the two
    sentences' log-lengths; 0 for sentences too short to take a meaningful log."""
    if len(a) < 2 or len(b) < 2:
        return 0.0
    overlap = len(a & b)
    if overlap == 0:
        return 0.0
    denom = math.log(len(a)) + math.log(len(b))
    return overlap / denom if denom > 0 else 0.0


def _pagerank(
    matrix: Sequence[Sequence[float]], *, damping: float = 0.85, iterations: int = 30
) -> list[float]:
    n = len(matrix)
    if n == 0:
        return []
    scores = [1.0 / n] * n
    row_sums = [sum(row) or 1.0 for row in matrix]
    for _ in range(iterations):
        new_scores = [(1 - damping) / n] * n
        for j in range(n):
            for i in range(n):
                weight = matrix[i][j]
                if weight > 0:
                    new_scores[j] += damping * weight / row_sums[i] * scores[i]
        scores = new_scores
    return scores


def extractive_summary(text: str, *, sentence_count: int = DEFAULT_SENTENCE_COUNT) -> str:
    """QA-09's extractive baseline: `sentence_count` sentences picked by TextRank,
    returned in their original reading order (not ranked order)."""
    sentences = split_sentences(text)
    if len(sentences) <= sentence_count:
        return " ".join(sentences)
    word_sets = [_words(s) for s in sentences]
    n = len(sentences)
    matrix = [
        [0.0 if i == j else _similarity(word_sets[i], word_sets[j]) for j in range(n)]
        for i in range(n)
    ]
    scores = _pagerank(matrix)
    top_indices = sorted(range(n), key=lambda i: scores[i], reverse=True)[:sentence_count]
    return " ".join(sentences[i] for i in sorted(top_indices))
