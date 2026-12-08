"""`POST /books/{slug}/steps/{step}/rerun` — rerun one step (STEP-09).

Requires `oneshot`, as §12 says: rerunning a step spends model calls, so it is not for
every authenticated user, unlike the routes that only correct data.

Two things decide what happens:

- **what the rerun invalidates** (STEP-09): the steps that depend on it go back to
  `pending`. The route does that itself rather than leaving it to the worker — a client
  that saw `done` on a step whose input has just changed would be told something false.
- **which worker to wake**: a step of sequence A goes to `worker-analysis`
  (`ingestion.requested`), a step of sequence B to `worker-generation`
  (`generation.requested`). Publishing the wrong one wakes a worker that would never run
  the step, and would re-derive the other sequence instead.

The route runs nothing itself (ARCH-06).
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from delonghi.api.auth import get_deps
from delonghi.api.permissions import require_role
from delonghi.api.routes.books import owned_book
from delonghi.api.routes.jobs import latest_job_for
from delonghi.core.errors import JobNotFoundError, UnknownStepError
from delonghi.core.events import GENERATION_REQUESTED, INGESTION_REQUESTED
from delonghi.core.models import JobStep, User
from delonghi.core.models.enums import Role, StepStatus
from delonghi.core.ports import Event
from delonghi.core.steps import SEQUENCE_B, STEP_DEPENDS_ON, transitive_dependents

router = APIRouter(tags=["steps"])


class RerunPlanned(BaseModel):
    job_id: str
    step: str
    scheduled_for: str
    invalidated: list[str]


@router.post("/books/{slug}/steps/{step}/rerun", status_code=202)
def rerun_step(
    slug: str,
    step: str,
    user: User = Depends(require_role(Role.ONESHOT)),
    deps: Any = Depends(get_deps),
) -> RerunPlanned:
    """STEP-09, ARCH-06: plan the rerun of `step` and invalidate what depends on it."""
    book = owned_book(deps, slug, user)
    if step not in STEP_DEPENDS_ON:
        raise UnknownStepError(f"unknown step {step!r}")

    job = latest_job_for(deps, slug)
    if job is None:
        raise JobNotFoundError(f"no job for document {book.slug!r}")

    now = deps.clock.now()
    dependents = set(transitive_dependents(step))
    # A `skipped` step stays skipped: P4 and P6 of an article were not skipped because
    # they were up to date, but because they do not apply (SEQ-03).
    invalidated = [
        entry.step
        for entry in job.steps
        if entry.step in dependents and entry.status is not StepStatus.SKIPPED
    ]

    steps: list[JobStep] = []
    for entry in job.steps:
        if entry.step == step:
            # `scheduled` is how a worker finds the work (`worker.context
            # .scheduled_steps`); `pending` would say nothing about this request.
            steps.append(JobStep(step=entry.step, status=StepStatus.SCHEDULED, scheduled_for=now))
        elif entry.step in invalidated:
            steps.append(JobStep(step=entry.step))
        else:
            steps.append(entry)
    deps.state_store.save_job(job.model_copy(update={"steps": steps}))

    event = GENERATION_REQUESTED if step in SEQUENCE_B else INGESTION_REQUESTED
    deps.event_publisher.publish(
        Event(
            event=event,
            slug=book.slug,
            version=job.version,
            timestamp=now,
            payload={"job_id": job.id, "reason": "rerun", "steps": [step]},
        )
    )
    return RerunPlanned(
        job_id=job.id, step=step, scheduled_for=now.isoformat(), invalidated=invalidated
    )
