"""Quality alerts and review helpers between sequences A and B (SEQ-09, SEQ-11).

The facts behind the alerts come from P6 (verified ratio), P4 (empty TOC) and P8
(plan corrected), all derived from the `Book`; the sequence runner accepts another
provider.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from pydantic import Field as PydanticField

from delonghi.core import paths
from delonghi.core.artifacts import read_jsonl
from delonghi.core.errors import ArtifactNotFoundError
from delonghi.core.models import (
    Book,
    DocumentKind,
    DocumentState,
    PageText,
    QualityAlert,
    SummaryPlan,
    TocEntry,
    TocEntryStatus,
)
from delonghi.core.models.base import CoreModel
from delonghi.core.ports import StateStore, Storage
from delonghi.core.steps import SEQUENCE_A

VERIFIED_STATUSES = frozenset({TocEntryStatus.VERIFIED, TocEntryStatus.SHIFTED})


class AnalysisFindings(CoreModel):
    """Facts from sequence A that may raise an alert (SEQ-09)."""

    verified_ratio: float | None = PydanticField(default=None, ge=0.0, le=1.0)
    toc_empty: bool = False
    is_article: bool = False
    plan_corrected: bool = False


def findings_from_book(book: Book) -> AnalysisFindings:
    """Verified ratio and empty TOC from `book.toc`; `plan_corrected` from `book.summary_plan`."""
    toc = book.toc
    is_article = book.document_kind is DocumentKind.ARTICLE
    # An article has no TOC (§5.2): a TOC left from a former `book` classification is ignored.
    ratio = (
        sum(entry.status in VERIFIED_STATUSES for entry in toc) / len(toc)
        if toc and not is_article
        else None
    )
    plan_corrected = book.summary_plan is not None and book.summary_plan.corrected
    return AnalysisFindings(
        verified_ratio=ratio,
        toc_empty=not toc,
        is_article=is_article,
        plan_corrected=plan_corrected,
    )


def quality_alerts(findings: AnalysisFindings, min_verified_ratio: float) -> list[QualityAlert]:
    """The three SEQ-09 conditions, in a fixed order. Any alert makes the review mandatory."""
    alerts: list[QualityAlert] = []
    if findings.verified_ratio is not None and findings.verified_ratio < min_verified_ratio:
        alerts.append(
            QualityAlert(
                code="LOW_VERIFIED_RATIO",
                message=(
                    f"only {findings.verified_ratio:.0%} of TOC entries verified or shifted "
                    f"(minimum {min_verified_ratio:.0%})"
                ),
            )
        )
    if findings.toc_empty and not findings.is_article:
        alerts.append(QualityAlert(code="TOC_NOT_FOUND", message="no table of contents found"))
    if findings.plan_corrected:
        alerts.append(
            QualityAlert(
                code="PLAN_CORRECTED", message="summary plan corrected for an invariant violation"
            )
        )
    return alerts


def awaiting_since(store: StateStore, slug: str) -> datetime | None:
    """End of the last analysis step of the document's jobs."""
    ends = [
        step.ended_at
        for job in store.list_jobs(slug=slug)
        for step in job.steps
        if step.ended_at is not None and step.step in SEQUENCE_A
    ]
    return max(ends, default=None)


def stale_documents(store: StateStore, *, now: datetime, stale_after_days: int) -> list[Book]:
    """Documents awaiting validation for more than `stale_after_days` (SEQ-11)."""
    limit = timedelta(days=stale_after_days)
    stale: list[Book] = []
    for book in store.list_books(state=DocumentState.AWAITING_VALIDATION):
        since = awaiting_since(store, book.slug)
        if since is not None and now - since > limit:
            stale.append(book)
    return stale


def vision_fallback_pages(storage: Storage, slug: str, version: int) -> tuple[int, int]:
    """Pages reprocessed by the `VisionProvider`, out of the pages P5 extracted (P5-11).

    The flag is per page (`PageText.ocr_fallback`) and P5 persists it in
    `05_extract/pages.jsonl`, the same file `review_summary` reads for the
    low-confidence pages — so NFR-41's share needs no new field.

    The denominator is the number of **extracted** pages, not `Book.page_count`: a
    document whose P5 has not run has no extracted page, and counting its pages would
    make the share fall with every new upload, as if the vision fallback were receding.
    A document without the artefact therefore contributes nothing at all.
    """
    try:
        pages = read_jsonl(storage, paths.step_file(slug, version, "P5", "pages.jsonl"), PageText)
    except ArtifactNotFoundError:
        return 0, 0
    return sum(1 for page in pages if page.ocr_fallback), len(pages)


class ReviewSummary(CoreModel):
    """Everything a human reviews before validating a document (`delonghi review`)."""

    slug: str
    state: DocumentState
    toc: list[TocEntry]
    low_confidence_pages: list[int]
    plan: SummaryPlan | None
    alerts: list[QualityAlert]


def review_summary(storage: Storage, book: Book, version: int) -> ReviewSummary:
    """TOC, low-confidence pages (P5), summary plan and alerts, for `delonghi review`."""
    try:
        pages = read_jsonl(
            storage, paths.step_file(book.slug, version, "P5", "pages.jsonl"), PageText
        )
        low_confidence_pages = [p.index for p in pages if p.low_confidence]
    except ArtifactNotFoundError:
        low_confidence_pages = []
    return ReviewSummary(
        slug=book.slug,
        state=book.state,
        toc=book.toc,
        low_confidence_pages=low_confidence_pages,
        plan=book.summary_plan,
        alerts=book.validation.alerts,
    )
