"""P6 — `toc_verify`: table of contents, second pass (P6-01 to P6-10, ADR-008).

Each draft entry (P4) is matched against the content extracted by P5 (P6-01, P6-02),
corrected against printed page numbers when they disagree with the matched page
(P6-05), then grouped into offset segments per numbering system (P6-04, P6-07) to
decide its final status (P6-06). An `article` is `skipped` without reading any P4/P5
artifact (P6-10), exactly like `TocDraftStep` (P4-09).

This step seeds `Book.toc` and `Book.page_offsets` (SPEC.md §14) with its result, the
same way P0/P2/P3 write their own output onto `Book` (`ctx.ports.state_store.save_book`)
— `SequenceRunner.revise_toc` later overwrites `Book.toc` on a human correction (SEQ-06,
P6-09). P6-08 (quality alert on a low verified ratio) then follows generically from
`Book.toc` through `delonghi.core.review.findings_from_book`/`quality_alerts`, with no
extra logic needed here.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from delonghi.core.artifacts import read_jsonl, read_model, write_json
from delonghi.core.config import TocVerifyConfig
from delonghi.core.models import (
    DoclingExtraction,
    DocumentKind,
    NumberingSystem,
    OffsetSegment,
    PageText,
    StepStatus,
    TocDraftResult,
    TocEntry,
    TocEntryStatus,
    VerifiedToc,
)
from delonghi.core.steps.base import StepContext, StepResult
from delonghi.core.toc.matching import (
    Candidate,
    Match,
    find_match,
    page_text_candidates,
    title_candidates,
)
from delonghi.core.toc.offsets import OffsetPoint, build_segments, resolve_offsets

STEP_ID = "P6"
VERIFIED_FILE = "verified.json"


def _expected_page(entry: TocEntry) -> int | None:
    return entry.pdf_page if entry.pdf_page is not None else entry.declared_page_value


def _correct_page(
    pdf_page: int,
    declared_value: int,
    declared_system: NumberingSystem,
    pages_by_index: Mapping[int, PageText],
    window: int,
) -> int:
    """P6-05: trust the matched page's own printed number first; otherwise a nearby
    page whose printed number confirms `declared_value` corrects it."""
    page = pages_by_index.get(pdf_page)
    if _confirms(page, declared_value, declared_system):
        return pdf_page
    for delta in range(1, window + 1):
        for candidate_page in (pdf_page - delta, pdf_page + delta):
            candidate = pages_by_index.get(candidate_page)
            if _confirms(candidate, declared_value, declared_system):
                return candidate_page
    return pdf_page


def _confirms(page: PageText | None, declared_value: int, declared_system: NumberingSystem) -> bool:
    return (
        page is not None
        and page.printed_page_system == declared_system
        and page.printed_page_value == declared_value
    )


def _offsets_and_segments(
    entries: Sequence[TocEntry], pdf_pages: Sequence[int | None]
) -> tuple[list[int | None], list[OffsetSegment]]:
    """P6-04, P6-07: one resolved offset per entry (`None` where it does not apply: no
    declared page value, or no match), and the `OffsetSegment` list for `Book.page_offsets`
    (§14) — both segmented independently per numbering system."""
    offsets: list[int | None] = [None] * len(entries)
    by_system: dict[NumberingSystem, list[int]] = {}
    for i, (entry, pdf_page) in enumerate(zip(entries, pdf_pages, strict=True)):
        if entry.declared_page_value is not None and pdf_page is not None:
            by_system.setdefault(entry.declared_page_system, []).append(i)
    segments: list[OffsetSegment] = []
    for system, indices in by_system.items():
        points = [
            OffsetPoint(declared_value=entries[i].declared_page_value, pdf_page=pdf_pages[i])  # type: ignore[arg-type]
            for i in indices
        ]
        for i, offset in zip(indices, resolve_offsets(points), strict=True):
            offsets[i] = offset
        segments += build_segments(points, system)
    return offsets, segments


def _status(match: Match | None, threshold: float, offset: int | None) -> TocEntryStatus:
    if match is None:
        return TocEntryStatus.MISSING
    if match.score < threshold:
        return TocEntryStatus.FUZZY
    if offset is not None and offset != 0:
        return TocEntryStatus.SHIFTED
    return TocEntryStatus.VERIFIED


class TocVerifyStep:
    id = STEP_ID
    name = "toc_verify"
    depends_on: tuple[str, ...] = ("P4", "P5")

    def run(self, ctx: StepContext) -> StepResult:
        book = ctx.ports.state_store.get_book(ctx.slug)
        if book is not None and book.document_kind is DocumentKind.ARTICLE:
            return StepResult(
                status=StepStatus.SKIPPED, message="article: no table of contents (P6-10)"
            )

        settings = ctx.config.steps.toc.verify
        draft = read_model(ctx.storage, ctx.artifact_of("P4", "draft.json"), TocDraftResult)
        docling = read_model(ctx.storage, ctx.artifact_of("P5", "docling.json"), DoclingExtraction)
        pages = read_jsonl(ctx.storage, ctx.artifact_of("P5", "pages.jsonl"), PageText)

        titles = title_candidates(docling.pages)
        texts = page_text_candidates(pages)
        pages_by_index = {p.index: p for p in pages}

        matches = [self._match(entry, titles, texts, settings) for entry in draft.entries]
        pdf_pages = [
            self._correct(entry, match, pages_by_index, settings)
            for entry, match in zip(draft.entries, matches, strict=True)
        ]
        offsets, segments = _offsets_and_segments(draft.entries, pdf_pages)

        entries = [
            entry.model_copy(
                update={
                    "pdf_page": pdf_page,
                    "status": _status(match, settings.fuzzy_threshold, offset),
                    "match_score": match.score if match is not None else None,
                    "matched_text": match.text if match is not None else None,
                }
            )
            for entry, match, pdf_page, offset in zip(
                draft.entries, matches, pdf_pages, offsets, strict=True
            )
        ]

        path = ctx.artifact(VERIFIED_FILE)
        write_json(ctx.storage, path, VerifiedToc(entries=entries))
        if book is not None:
            ctx.ports.state_store.save_book(
                book.model_copy(update={"toc": entries, "page_offsets": segments})
            )
        return StepResult(artifacts=[path])

    @staticmethod
    def _match(
        entry: TocEntry,
        titles: Sequence[Candidate],
        texts: Sequence[Candidate],
        settings: TocVerifyConfig,
    ) -> Match | None:
        return find_match(
            entry.title,
            titles,
            texts,
            expected_page=_expected_page(entry),
            window=settings.search_window_pages,
            threshold=settings.fuzzy_threshold,
        )

    @staticmethod
    def _correct(
        entry: TocEntry,
        match: Match | None,
        pages_by_index: Mapping[int, PageText],
        settings: TocVerifyConfig,
    ) -> int | None:
        if match is None:
            return None
        if entry.declared_page_value is None:
            return match.page
        return _correct_page(
            match.page,
            entry.declared_page_value,
            entry.declared_page_system,
            pages_by_index,
            settings.search_window_pages,
        )
