"""`GET /books/{slug}/review`, `POST /books/{slug}/validate` (SEQ-04, SEQ-05, SEQ-07).

ARCH-06: validation records the human decision, moves the document to
`generation_scheduled` and publishes the two events of §15. Sequence B itself is
run by the generation worker, never in the request cycle — which is also why the
off-peak decision (SCH-03) is left to the worker, the only side holding the
pricing grid.
"""

from __future__ import annotations

from collections.abc import Sequence as SequenceABC
from typing import Any, cast

from fastapi import APIRouter, Depends
from pydantic import BaseModel, JsonValue

from delonghi.api.auth import get_deps
from delonghi.api.permissions import require_role
from delonghi.api.routes.books import owned_book, visible_book
from delonghi.api.routes.jobs import latest_job_for
from delonghi.core.errors import InvalidStateTransitionError, JobNotFoundError
from delonghi.core.events import ANALYSIS_VALIDATED, GENERATION_REQUESTED
from delonghi.core.models import (
    Book,
    DocumentState,
    QualityAlert,
    StepStatus,
    SummaryPlan,
    TocEntry,
    User,
    Validation,
)
from delonghi.core.models.enums import Role
from delonghi.core.ports import Event
from delonghi.core.review import review_summary
from delonghi.core.state_machine import check_transition

router = APIRouter(tags=["review"])


class ReviewSummary(BaseModel):
    """Review digest of UI-22 and §12: TOC, plan, alerts and low-confidence pages.

    `low_confidence_pages` is not a nicety: with the vision fallback disabled — the
    default — P5 marks a page it could barely read `low_confidence` instead of
    reprocessing it, and P5-08 requires those pages to be *reported at review time*. A
    review digest without them asks a person to approve an extraction while hiding which
    pages are least likely to be right.

    The pages are read from P5's artifact by `core.review.review_summary`, the same
    function the CLI's `delonghi review` uses, so the two cannot drift.
    """

    toc: list[TocEntry]
    summary_plan: SummaryPlan | None
    alerts: list[QualityAlert]
    low_confidence_pages: list[int]


class ValidateRequest(BaseModel):
    changed: list[str] = []


def validate_document(deps: Any, slug: str, user: User, *, changed: SequenceABC[str] = ()) -> Book:
    """SEQ-04/SEQ-05/SEQ-07: record the validation, plan B, publish both events."""
    book = owned_book(deps, slug, user)
    if book.state is not DocumentState.AWAITING_VALIDATION:
        raise InvalidStateTransitionError(f"cannot validate a document in state {book.state}")
    job = latest_job_for(deps, slug)
    if job is None:
        raise JobNotFoundError(f"no job for document {slug!r}")

    now = deps.clock.now()
    check_transition(book.state, DocumentState.GENERATION_SCHEDULED)
    # SEQ-05: keep what review already recorded (a TOC edit, a plan edit, a kind
    # change) and add what the caller reports, exactly as `SequenceRunner` does.
    merged_changed: list[str] = list(dict.fromkeys([*book.validation.changed, *changed]))
    validated = book.model_copy(
        update={
            "validation": Validation(
                validated_by=user.id,
                validated_at=now,
                changed=merged_changed,
                alerts=book.validation.alerts,
            ),
            "state": DocumentState.GENERATION_SCHEDULED,
        }
    )
    deps.state_store.save_book(validated)

    scheduled_for = min(
        (
            entry.scheduled_for
            for entry in job.steps
            if entry.status is StepStatus.SCHEDULED and entry.scheduled_for is not None
        ),
        default=None,
    )
    envelope: dict[str, JsonValue] = {
        "job_id": job.id,
        "validated_by": user.id,
        "changed": cast("list[JsonValue]", merged_changed),
    }
    deps.event_publisher.publish(
        Event(
            event=ANALYSIS_VALIDATED,
            slug=slug,
            version=job.version,
            timestamp=now,
            payload=envelope,
        )
    )
    deps.event_publisher.publish(
        Event(
            event=GENERATION_REQUESTED,
            slug=slug,
            version=job.version,
            timestamp=now,
            payload={
                "job_id": job.id,
                "llm_schedule": job.llm_schedule.value,
                "scheduled_for": scheduled_for.isoformat() if scheduled_for else None,
            },
        )
    )
    return validated


@router.get("/books/{slug}/review")
def get_review(
    slug: str,
    user: User = Depends(require_role(Role.TESTER)),
    deps: Any = Depends(get_deps),
) -> ReviewSummary:
    book = visible_book(deps, slug, user)
    summary = review_summary(deps.storage, book, book.current_version)
    return ReviewSummary(
        toc=summary.toc,
        summary_plan=summary.plan,
        alerts=summary.alerts,
        low_confidence_pages=summary.low_confidence_pages,
    )


@router.post("/books/{slug}/validate")
def validate_book(
    slug: str,
    body: ValidateRequest,
    user: User = Depends(require_role(Role.TESTER)),
    deps: Any = Depends(get_deps),
) -> Book:
    return validate_document(deps, slug, user, changed=body.changed)
