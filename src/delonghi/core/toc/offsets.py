"""Offset segments for P6 (P6-04, P6-07).

A segment is a run of consecutive entries (within one numbering system, P6-07)
sharing a constant `pdf_page - declared_page_value` offset. A change sustained over at
least two consecutive entries starts a new segment (P6-04). A single-entry deviation
is not a rupture only when it is a genuine, bounded anomaly — sandwiched between a
segment and its own continuation (the same offset before and after it); it then
resolves to that surrounding offset. A single-entry run with nothing to compare it to
on one side (the first or last run) is not "surrounded" by anything and stands as its
own short segment instead.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from delonghi.core.models.enums import NumberingSystem
from delonghi.core.models.toc import OffsetSegment


@dataclass(frozen=True)
class OffsetPoint:
    """One matched entry with a declared page value, to resolve into a segment."""

    declared_value: int
    pdf_page: int


def raw_offsets(points: Sequence[OffsetPoint]) -> list[int]:
    return [p.pdf_page - p.declared_value for p in points]


def _runs(raw: Sequence[int]) -> list[tuple[int, int, int]]:
    """`(value, start, length)` for each maximal run of equal consecutive values."""
    runs: list[tuple[int, int, int]] = []
    i, n = 0, len(raw)
    while i < n:
        j = i
        while j < n and raw[j] == raw[i]:
            j += 1
        runs.append((raw[i], i, j - i))
        i = j
    return runs


def resolve_offsets(points: Sequence[OffsetPoint]) -> list[int]:
    """One offset per point, in order (P6-04)."""
    raw = raw_offsets(points)
    runs = _runs(raw)
    resolved = [0] * len(raw)
    for index, (value, start, length) in enumerate(runs):
        if length == 1 and 0 < index < len(runs) - 1:
            before, after = runs[index - 1][0], runs[index + 1][0]
            if before == after:
                value = before
        resolved[start : start + length] = [value] * length
    return resolved


def build_segments(points: Sequence[OffsetPoint], system: NumberingSystem) -> list[OffsetSegment]:
    """`OffsetSegment` list for one numbering system (P6-04, P6-07, `Book.page_offsets`
    §14), from the resolved, smoothed offsets: an isolated deviation stays merged into
    its surrounding segment rather than splitting it in two."""
    resolved = resolve_offsets(points)
    return [
        OffsetSegment(
            system=system,
            from_pdf_page=points[start].pdf_page,
            to_pdf_page=points[start + length - 1].pdf_page,
            offset=value,
        )
        for value, start, length in _runs(resolved)
    ]
