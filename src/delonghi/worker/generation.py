"""`worker-generation`: the Cloud Run Job running sequence B (ARCH-41, SEQ-02).

Triggered by `generation.requested`, and also the target of the Cloud Scheduler
resume (`delonghi.worker.resume`, SCH-05).

Two kinds of work arrive here, and the *job* tells them apart — not the event
payload, which a Cloud Run Job never sees (it receives job ids through its
environment):

- a validated document awaiting generation (`generation_scheduled`, or `failed`
  during B): the whole sequence B runs, with its `Book.state` transitions;
- a targeted re-run on a document that already finished, which is what
  `POST /books/{slug}/translations` asks for: only the steps the API marked
  `scheduled` are run, and `Book.state` stays `completed`. Running the full
  sequence B there would be refused by `run_generation` (SEQ-02) and would redo
  far more than was asked.

The off-peak decision (SCH-03) is taken here in both cases: the API leaves it to
the worker because the worker is the side that holds the pricing grid.
"""

from __future__ import annotations

import logging
import sys

from delonghi.core.errors import JobNotFoundError, NothingToGenerateError
from delonghi.core.models import Book, DocumentState, IngestionJob, LlmSchedule, StepStatus
from delonghi.core.models import Sequence as SequenceName
from delonghi.core.scheduling import mark_scheduled, resume_time, steps_to_defer
from delonghi.core.sequences import SEQUENCE_B, SequenceReport
from delonghi.worker.context import WorkerContext, job_ids, run_each, task_share, worker_context

_LOGGER = logging.getLogger("delonghi.worker.generation")


def awaits_generation(job: IngestionJob, book: Book) -> bool:
    """SEQ-02: the document is validated for sequence B, or B failed and may restart."""
    if book.state is DocumentState.GENERATION_SCHEDULED:
        return True
    return book.state is DocumentState.FAILED and job.sequence is SequenceName.B


def scheduled_steps(job: IngestionJob) -> list[str]:
    """Steps the API or a previous deferral left `scheduled`, in sequence order."""
    return [entry.step for entry in job.steps if entry.status is StepStatus.SCHEDULED]


def _defer(ctx: WorkerContext, job: IngestionJob, book: Book, steps: list[str]) -> SequenceReport:
    scheduled_for = resume_time(ctx.ports.pricing_grid, ctx.ports.clock.now())  # type: ignore[arg-type]
    mark_scheduled(ctx.ports.state_store, job, steps, scheduled_for)  # type: ignore[arg-type]
    _LOGGER.info("deferred %s of %s to %s", steps, job.id, scheduled_for)
    return SequenceReport(state=book.state, alerts=book.validation.alerts)


def _should_defer(ctx: WorkerContext, job: IngestionJob) -> bool:
    """SCH-03: defer only an `off_peak` job, and only while `now` is actually peak."""
    if job.llm_schedule is not LlmSchedule.OFF_PEAK or ctx.ports.pricing_grid is None:
        return False
    return resume_time(ctx.ports.pricing_grid, ctx.ports.clock.now()) is not None


def generate_or_defer(ctx: WorkerContext, job_id: str) -> SequenceReport:
    """Run (or defer) the generation work this job is carrying."""
    store = ctx.ports.state_store
    job = store.get_job(job_id)
    if job is None:
        raise JobNotFoundError(f"no job {job_id!r}")
    book = store.get_book(job.slug)
    if book is None:
        raise JobNotFoundError(f"job {job_id!r} points at the unknown document {job.slug!r}")

    if awaits_generation(job, book):
        if _should_defer(ctx, job):
            return _defer(ctx, job, book, steps_to_defer(SEQUENCE_B))
        return ctx.runner.run_generation(job_id)

    targeted = scheduled_steps(job)
    if not targeted:
        raise NothingToGenerateError(
            f"job {job_id!r} has nothing to generate: {book.slug} is {book.state.value} "
            "and no step is scheduled"
        )
    # SCH-04 forbids deferring a step that is not billed by window, so only the
    # billed subset is ever postponed; if none is billed, the work runs now.
    billed = steps_to_defer(targeted)
    if billed and _should_defer(ctx, job):
        return _defer(ctx, job, book, billed)

    # GEN-12: a step runs in isolation from the artifacts of the previous ones.
    outcomes = ctx.runner.orchestrator.run_steps(job_id, targeted)
    _LOGGER.info("re-ran %s of %s on %s", targeted, job_id, book.slug)
    return SequenceReport(state=book.state, outcomes=outcomes, alerts=book.validation.alerts)


def main() -> int:
    with worker_context() as ctx:
        share = task_share(job_ids(ctx))
        if not share:
            _LOGGER.warning("no job to generate (DELONGHI_JOB_IDS/DELONGHI_BATCH_ID empty)")
            return 0
        failures = run_each(share, "generation", lambda job_id: generate_or_defer(ctx, job_id))
    return 1 if failures else 0


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    sys.exit(main())
