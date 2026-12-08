"""`GET /admin/dashboard`: the aggregated indicators of NFR-41, and SEQ-11's flag.

Everything is computed on the fly from `StateStore`, `UsageLedger` and `Storage`: no
indicator is persisted.

The share of pages that went through P5's vision fallback was long reported here as
incalculable. That was wrong: `PageText.ocr_fallback` marks each page P5 reprocessed
(P5-11) and P5 persists it in `05_extract/pages.jsonl`, so both terms of the ratio are
readable through the `Storage` port the API already injects. It is read by
`core.review.vision_fallback_pages`, next to the function that reads the same file for
the low-confidence pages. The cost is one artefact read per document: acceptable on an
admin-only screen, and the reason to persist a counter one day — not a reason to leave
an indicator of a DOIT requirement out.

SEQ-11's flag — documents awaiting validation for too long — comes from
`core.review.stale_documents`, the function `delonghi review` already uses, and
the threshold from the effective configuration (`review.stale_after_days`,
`AdminDefaults` included). Recomputing either here would let the dashboard and
the CLI disagree about which documents are in trouble.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from delonghi.api.auth import get_deps
from delonghi.api.permissions import require_role
from delonghi.api.routes.admin_config import resolve_config
from delonghi.core.config import load_config
from delonghi.core.errors import ConfigError
from delonghi.core.models import Book, StepStatus, User
from delonghi.core.models.enums import Role
from delonghi.core.models.provenance import Provenance
from delonghi.core.review import awaiting_since, stale_documents, vision_fallback_pages
from delonghi.core.usage import aggregate

router = APIRouter(prefix="/admin", tags=["admin"])

_LOGGER = logging.getLogger("delonghi.api.admin")

_FINISHED = {StepStatus.DONE, StepStatus.FAILED}


class Dashboard(BaseModel):
    documents_by_status: dict[str, int]
    cost_by_month: dict[str, float]
    cost_by_model: dict[str, float]
    cost_by_document: dict[str, float]
    duration_by_step: dict[str, float]
    runs_by_step: dict[str, int]
    """How many timed runs `duration_by_step` sums, so an average is reconstructible."""
    error_rate: float
    pages_processed: int
    manual_toc_ratio: float
    vision_fallback_ratio: float
    """NFR-41: pages reprocessed by the vision fallback, over the pages P5 extracted."""
    stale_awaiting_validation: list[str]
    """SEQ-11: the slugs awaiting validation for too long, the longest wait first.

    Slugs rather than whole documents: the dashboard flags them, and the review
    screen is one click away by slug. The order is this route's choice — SEQ-11
    asks for a flag and says nothing about ordering — and oldest first is the
    order in which a human would work through them.
    """


def _ratio(part: int, whole: int) -> float:
    return part / whole if whole else 0.0


def _stale_after_days(deps: Any) -> int:
    """SEQ-11's threshold, from the effective configuration — or the reference value.

    An `AdminDefaults` fragment that no longer validates must not take the whole
    dashboard down: the seven other indicators would disappear with the threshold,
    precisely on the screen an admin opens to diagnose. The refusal is logged and the
    reference default applies, so the flag stays conservative rather than absent.
    """
    try:
        return int(resolve_config(deps).review.stale_after_days)
    except ConfigError:
        _LOGGER.exception("invalid admin default configuration, falling back to the reference")
        return int(load_config().review.stale_after_days)


@router.get("/dashboard")
def get_dashboard(
    _: User = Depends(require_role(Role.ADMIN)), deps: Any = Depends(get_deps)
) -> Dashboard:
    books = deps.state_store.list_books()
    jobs = deps.state_store.list_jobs()
    records = deps.usage_ledger.list_records()
    now = deps.clock.now()
    stale = stale_documents(deps.state_store, now=now, stale_after_days=_stale_after_days(deps))

    documents_by_status: dict[str, int] = {}
    toc_entries = 0
    manual_entries = 0
    pages = 0
    vision_pages = 0
    extracted_pages = 0
    for book in books:
        documents_by_status[book.state.value] = documents_by_status.get(book.state.value, 0) + 1
        pages += book.page_count or 0
        toc_entries += len(book.toc)
        manual_entries += sum(1 for entry in book.toc if entry.source is Provenance.MANUAL)
        # One global ratio, not the mean of the per-document ratios: a one-page document
        # entirely reprocessed would otherwise weigh as much as a thousand-page book.
        fallback, extracted = vision_fallback_pages(deps.storage, book.slug, book.current_version)
        vision_pages += fallback
        extracted_pages += extracted

    duration_by_step: dict[str, float] = {}
    runs_by_step: dict[str, int] = {}
    finished = 0
    failed = 0
    for job in jobs:
        for entry in job.steps:
            if entry.status in _FINISHED:
                finished += 1
                if entry.status is StepStatus.FAILED:
                    failed += 1
            if entry.started_at is not None and entry.ended_at is not None:
                elapsed = (entry.ended_at - entry.started_at).total_seconds()
                duration_by_step[entry.step] = duration_by_step.get(entry.step, 0.0) + elapsed
                runs_by_step[entry.step] = runs_by_step.get(entry.step, 0) + 1

    return Dashboard(
        documents_by_status=documents_by_status,
        cost_by_month={k: t.cost_usd for k, t in aggregate(records, "month").items()},
        cost_by_model={k: t.cost_usd for k, t in aggregate(records, "model").items()},
        cost_by_document={k: t.cost_usd for k, t in aggregate(records, "document").items()},
        duration_by_step=duration_by_step,
        runs_by_step=runs_by_step,
        error_rate=_ratio(failed, finished),
        pages_processed=pages,
        manual_toc_ratio=_ratio(manual_entries, toc_entries),
        vision_fallback_ratio=_ratio(vision_pages, extracted_pages),
        stale_awaiting_validation=[book.slug for book in _oldest_first(deps, stale)],
    )


_UNDATED = datetime.min.replace(tzinfo=UTC)
"""Sorted first: a stale document always has a date — it is what made it stale —
but the type allows `None`, and a flagged document must not fall out of the list
for want of an order."""


def _oldest_first(deps: Any, books: list[Book]) -> list[Book]:
    """Longest wait first, the slug breaking a tie so the order never wobbles."""
    return sorted(
        books,
        key=lambda book: (awaiting_since(deps.state_store, book.slug) or _UNDATED, book.slug),
    )
