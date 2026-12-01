"""Quality score of a TOC draft (P4-07).

    score = 0.35 × monotony + 0.25 × levels + 0.15 × count + 0.25 × coverage

- monotony: share of consecutive pairs of declared page values that do not decrease,
  pairs being compared within the same numbering system (front matter in roman numerals
  then a restart in arabic numerals is normal); 0 with fewer than two values.
- levels: share of entries whose level is at most one more than the previous one (the
  first entry must be at level 1); no jump of more than one level.
- count: number of entries, saturating at `FULL_COUNT` (5) entries.
- coverage: span of the positional page values (arabic, arabic-indic, persian; or the PDF
  pages for bookmarks) over the
  document length, capped at 1.

The weights favour the page sequence, the strongest sign of a real TOC. The result is in
[0, 1]; an empty draft scores 0.
"""

from __future__ import annotations

from collections.abc import Sequence
from itertools import pairwise

from delonghi.core.models import NumberingSystem, TocEntry

WEIGHTS = {"monotony": 0.35, "levels": 0.25, "count": 0.15, "coverage": 0.25}
POSITIONAL = frozenset(
    {NumberingSystem.ARABIC, NumberingSystem.ARABIC_INDIC, NumberingSystem.PERSIAN}
)
FULL_COUNT = 5


def monotony(entries: Sequence[TocEntry]) -> float:
    values = [
        (e.declared_page_system, e.declared_page_value)
        for e in entries
        if e.declared_page_value is not None
    ]
    pairs = [(a, b) for (sa, a), (sb, b) in pairwise(values) if sa == sb]
    if not pairs:
        return 0.0
    return sum(b >= a for a, b in pairs) / len(pairs)


def level_consistency(entries: Sequence[TocEntry]) -> float:
    if not entries:
        return 0.0
    ok = entries[0].level == 1
    ok_count = int(ok) + sum(b.level - a.level <= 1 for a, b in pairwise(entries))
    return ok_count / len(entries)


def count_score(entries: Sequence[TocEntry]) -> float:
    return min(len(entries), FULL_COUNT) / FULL_COUNT


def coverage(entries: Sequence[TocEntry], page_count: int) -> float:
    pages = [
        e.declared_page_value
        for e in entries
        if e.declared_page_value is not None and e.declared_page_system in POSITIONAL
    ] or [e.pdf_page for e in entries if e.pdf_page is not None]
    if len(pages) < 2 or page_count <= 0:
        return 0.0
    return min(1.0, (max(pages) - min(pages)) / page_count)


def quality_score(entries: Sequence[TocEntry], page_count: int) -> float:
    if not entries:
        return 0.0
    parts = {
        "monotony": monotony(entries)
        if any(e.declared_page_value is not None for e in entries)
        else _pdf_monotony(entries),
        "levels": level_consistency(entries),
        "count": count_score(entries),
        "coverage": coverage(entries, page_count),
    }
    return round(sum(WEIGHTS[name] * value for name, value in parts.items()), 4)


def _pdf_monotony(entries: Sequence[TocEntry]) -> float:
    """Bookmarks carry PDF pages rather than declared values."""
    pages = [e.pdf_page for e in entries if e.pdf_page is not None]
    pairs = list(pairwise(pages))
    return sum(b >= a for a, b in pairs) / len(pairs) if pairs else 0.0
