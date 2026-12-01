"""Approximate title matching for P6 (P6-01, P6-02, ADR-028).

`find_match` first searches the ±`window` pages around the entry's expected page,
then the whole document if nothing reaches `threshold`; titles detected by Docling are
tried before the fallback of each page's full flow text (P6-01). A match scoring under
`MISSING_FLOOR` is discarded as noise rather than kept as a weak `fuzzy` result: plain
character-level similarity between two unrelated short titles easily reaches 20-40 on
`token_set_ratio` without sharing a single real word, so a floor well above that and
clearly under `fuzzy_threshold` separates an actual (if imperfect) match from no match
at all. Not specified by `SPEC.md`; a heuristic like P5's caption/footnote conventions.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from rapidfuzz import fuzz

from delonghi.core.models.extraction import BlockType, ExtractedPage, PageText
from delonghi.core.text.normalize import normalize

MISSING_FLOOR = 50.0


@dataclass(frozen=True)
class Candidate:
    """One page's text available for matching: a detected title or the full page flow."""

    page: int
    text: str


@dataclass(frozen=True)
class Match:
    page: int
    score: float
    text: str


def title_candidates(pages: Sequence[ExtractedPage]) -> list[Candidate]:
    """Titles detected by Docling (P6-01)."""
    return [
        Candidate(page=block.page, text=block.text)
        for page in pages
        for block in page.blocks
        if block.type is BlockType.TITLE
    ]


def page_text_candidates(pages: Sequence[PageText]) -> list[Candidate]:
    """Fallback: each page's full cleaned flow text (P6-01)."""
    return [Candidate(page=page.index, text=page.text) for page in pages]


def _best(title: str, candidates: Sequence[Candidate]) -> Match | None:
    normalized_title = normalize(title)
    if not normalized_title:
        return None
    scored = [
        (candidate, fuzz.token_set_ratio(normalized_title, normalized_text))
        for candidate in candidates
        if (normalized_text := normalize(candidate.text))
    ]
    if not scored:
        return None
    candidate, score = max(scored, key=lambda item: item[1])
    return Match(page=candidate.page, score=score, text=candidate.text)


def _window(
    candidates: Sequence[Candidate], expected_page: int | None, window: int
) -> list[Candidate]:
    if expected_page is None:
        return []
    return [c for c in candidates if abs(c.page - expected_page) <= window]


def find_match(
    title: str,
    titles: Sequence[Candidate],
    texts: Sequence[Candidate],
    *,
    expected_page: int | None,
    window: int,
    threshold: float,
) -> Match | None:
    """P6-01, P6-02: the first match reaching `threshold` (titles then page text, each
    tried in the ±`window` pages first and then the whole document); otherwise the best
    match found overall, or `None` if even that falls under `MISSING_FLOOR`."""
    best_overall: Match | None = None
    for candidates in (titles, texts):
        for pool in (_window(candidates, expected_page, window), candidates):
            match = _best(title, pool)
            if match is None:
                continue
            if best_overall is None or match.score > best_overall.score:
                best_overall = match
            if match.score >= threshold:
                return match
    if best_overall is not None and best_overall.score >= MISSING_FLOOR:
        return best_overall
    return None
