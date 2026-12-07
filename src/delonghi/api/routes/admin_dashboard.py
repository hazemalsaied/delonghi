"""`GET /admin/dashboard`: the aggregated indicators of NFR-41.

Everything is computed on the fly from `StateStore` and `UsageLedger`: no indicator
is persisted. One indicator of NFR-41 is missing — the share of pages that went
through P5's vision fallback — because nothing in the data model records which
pages did: `UsageRecord.pages` exists only for per-page billed calls and does not
distinguish P5's fallback from the other vision calls, and no persisted field of
`Book` marks a page as vision-extracted. It needs a dedicated field (a
`/spec-change`), not a guess here.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from delonghi.api.auth import get_deps
from delonghi.api.permissions import require_role
from delonghi.core.models import StepStatus, User
from delonghi.core.models.enums import Role
from delonghi.core.models.provenance import Provenance
from delonghi.core.usage import aggregate

router = APIRouter(prefix="/admin", tags=["admin"])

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


def _ratio(part: int, whole: int) -> float:
    return part / whole if whole else 0.0


@router.get("/dashboard")
def get_dashboard(
    _: User = Depends(require_role(Role.ADMIN)), deps: Any = Depends(get_deps)
) -> Dashboard:
    books = deps.state_store.list_books()
    jobs = deps.state_store.list_jobs()
    records = deps.usage_ledger.list_records()

    documents_by_status: dict[str, int] = {}
    toc_entries = 0
    manual_entries = 0
    pages = 0
    for book in books:
        documents_by_status[book.state.value] = documents_by_status.get(book.state.value, 0) + 1
        pages += book.page_count or 0
        toc_entries += len(book.toc)
        manual_entries += sum(1 for entry in book.toc if entry.source is Provenance.MANUAL)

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
    )
