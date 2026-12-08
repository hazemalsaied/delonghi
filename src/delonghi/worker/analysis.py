"""`worker-analysis`: the Cloud Run Job running sequence A (ARCH-41, SEQ-01).

Triggered by `ingestion.requested` (ARCH-40). One task per document in a batch
(ARCH-42): `DELONGHI_BATCH_ID` is expanded and each task takes its own share.

The job carries three different kinds of work, and telling them apart matters:

- a **fresh ingestion**, which runs all of sequence A;
- a **review edit** (a corrected table of contents, a changed document kind), which runs
  only what the edit invalidated and goes back to the review (SEQ-06);
- a **targeted rerun** on a document that is no longer under review — a cover
  rectification, a step rerun — which runs those steps and leaves the document's state
  alone.

Running sequence A for all three would be wrong twice over: `run_analysis` executes
*every* non-skipped step of P0 to P8 regardless of status, so a cover rectification
would re-pay P1, P3, P4, P5 and P8 (NFR-01, USE-06) and P6 would overwrite a table of
contents corrected by hand (GEN-15); and it moves the document to `analysis_running`,
which §5.3 refuses from `completed`.
"""

from __future__ import annotations

import logging
import sys
import traceback

from delonghi.core import cover_ops
from delonghi.core.errors import DelonghiError, JobNotFoundError, NothingToAnalyseError
from delonghi.core.logging import configure_logging, log_context
from delonghi.core.models import Book, CoverRectification, DocumentState, IngestionJob, StepError
from delonghi.core.models import Sequence as SequenceName
from delonghi.core.models.enums import StepStatus
from delonghi.core.orchestrator import StepOutcome
from delonghi.core.review_edits import ReviewEdit
from delonghi.core.sequences import SequenceReport
from delonghi.worker.context import (
    WorkerContext,
    cover_request,
    job_ids,
    run_each,
    scheduled_steps,
    task_share,
    worker_context,
)

_LOGGER = logging.getLogger("delonghi.worker.analysis")

COVER_STEP = "P2"
UNEXPECTED_ERROR = "UNEXPECTED_ERROR"


def awaits_analysis(job: IngestionJob, book: Book) -> bool:
    """SEQ-01: the document has never been analysed, or sequence A failed and may restart."""
    if book.state is DocumentState.ANALYSIS_PENDING:
        return True
    return book.state is DocumentState.FAILED and job.sequence is SequenceName.A


def analyse_or_resume(ctx: WorkerContext, job_id: str) -> SequenceReport:
    """Run the analysis work this job is carrying, whichever kind it is."""
    store = ctx.ports.state_store
    job = store.get_job(job_id)
    if job is None:
        raise JobNotFoundError(f"no job {job_id!r}")
    book = store.get_book(job.slug)
    if book is None:
        raise JobNotFoundError(f"job {job_id!r} points at the unknown document {job.slug!r}")

    # NFR-40: the document is bound here, around everything this job does. The work
    # that is not a `Step` — a cover rectification, a deferral, an ad-hoc
    # translation — is journalled outside the orchestrator, so without this the
    # failure of one document would not be findable by its `slug`.
    with log_context(slug=job.slug):
        if awaits_analysis(job, book):
            return ctx.runner.run_analysis(job_id)

        targeted = scheduled_steps(job)
        if not targeted:
            raise NothingToAnalyseError(
                f"job {job_id!r} has nothing to analyse: {book.slug} is {book.state.value} "
                "and no step is scheduled"
            )

        # A cover rectification is applied whenever P2 carries one, even alongside other
        # corrections: somebody who fixes the cover *and* the table of contents in the same
        # review marks P2, P7 and P8 at once. Letting `CoverStep` run instead would ignore
        # the request — and, on a document that already has a `manual` cover, skip outright
        # — so the choice would vanish with no error and no trace.
        outcomes: list[StepOutcome] = []
        rectification = cover_request(job, COVER_STEP)
        if rectification is not None:
            outcomes = _rectify_cover(ctx, job, rectification)
            targeted = [step for step in targeted if step != COVER_STEP]

        if book.state is DocumentState.AWAITING_VALIDATION:
            # A correction made during the review sends the document back to the review,
            # whatever it was (SEQ-06).
            _, fresh = _reload(ctx, job_id)
            report = ctx.runner.resume_review(
                job_id, ReviewEdit(book=fresh, job=job, rerun=tuple(targeted))
            )
            return report.model_copy(update={"outcomes": [*outcomes, *report.outcomes]})

        if not targeted:
            _, fresh = _reload(ctx, job_id)
            return SequenceReport(
                state=fresh.state, outcomes=outcomes, alerts=fresh.validation.alerts
            )

        report = ctx.runner.rerun_steps(job_id, targeted)
        return report.model_copy(update={"outcomes": [*outcomes, *report.outcomes]})


def _reload(ctx: WorkerContext, job_id: str) -> tuple[IngestionJob | None, Book]:
    store = ctx.ports.state_store
    job = store.get_job(job_id)
    book = store.get_book(job.slug) if job is not None else None
    if book is None:
        raise JobNotFoundError(f"no document for job {job_id!r}")
    return job, book


def _rectify_cover(
    ctx: WorkerContext, job: IngestionJob, rectification: CoverRectification
) -> list[StepOutcome]:
    """P2-04, P2-05: apply the rectification the person asked for.

    `cover_ops.rectify` is a module-level function, not a `Step`, so it cannot go
    through `orchestrator.run_steps` — the same situation as an ad-hoc translation. It
    also has to bypass `CoverStep`, which skips a document that already has a `manual`
    cover: a second rectification would otherwise be a permanent no-op.
    """
    try:
        cover_ops.rectify(job.slug, rectification, ports=ctx.ports)
    except Exception as exc:
        # `except Exception`, like the orchestrator (STEP-07): an untyped failure must
        # not leave the step `scheduled` with a past date, which the Cloud Scheduler
        # resume would replay at every off-peak window.
        _LOGGER.exception("cover rectification failed")
        error = StepError(
            code=exc.code if isinstance(exc, DelonghiError) else UNEXPECTED_ERROR,
            message=str(exc),
            trace=traceback.format_exc(),
        )
        _mark_step(ctx, job.id, COVER_STEP, StepStatus.FAILED, error=error)
        return [StepOutcome(step=COVER_STEP, status=StepStatus.FAILED, error=error)]
    _mark_step(ctx, job.id, COVER_STEP, StepStatus.DONE)
    _LOGGER.info("rectified the cover (%s)", rectification.operation.value)
    return [StepOutcome(step=COVER_STEP, status=StepStatus.DONE)]


def _mark_step(
    ctx: WorkerContext,
    job_id: str,
    step_id: str,
    status: StepStatus,
    *,
    error: StepError | None = None,
) -> None:
    """Record the outcome of work that bypassed the orchestrator (STEP-07).

    The request is cleared on success: a rectification that has been applied must not be
    applied again by a later resume.
    """
    store = ctx.ports.state_store
    job = store.get_job(job_id)
    if job is None:
        return
    now = ctx.ports.clock.now()
    store.save_job(
        job.model_copy(
            update={
                "steps": [
                    entry.model_copy(
                        update={
                            "status": status,
                            "ended_at": now,
                            "error": error,
                            "request": entry.request if status is StepStatus.FAILED else None,
                        }
                    )
                    if entry.step == step_id
                    else entry
                    for entry in job.steps
                ]
            }
        )
    )


def main() -> int:
    with worker_context() as ctx:
        share = task_share(job_ids(ctx))
        if not share:
            _LOGGER.warning("no job to analyse (DELONGHI_JOB_IDS/DELONGHI_BATCH_ID empty)")
            return 0
        failures = run_each(share, "analysis", lambda job_id: analyse_or_resume(ctx, job_id))
    return 1 if failures else 0


if __name__ == "__main__":
    configure_logging()
    sys.exit(main())
