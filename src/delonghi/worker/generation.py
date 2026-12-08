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
import traceback
from collections.abc import Sequence

from delonghi.core.config import SUPPORTED_LANGUAGES
from delonghi.core.errors import (
    DelonghiError,
    JobNotFoundError,
    NothingToGenerateError,
    UnsupportedLanguageError,
)
from delonghi.core.logging import configure_logging, log_context
from delonghi.core.models import (
    Book,
    DocumentState,
    IngestionJob,
    LlmSchedule,
    StepError,
    StepStatus,
)
from delonghi.core.models import Sequence as SequenceName
from delonghi.core.orchestrator import UNEXPECTED_ERROR, StepOutcome
from delonghi.core.scheduling import mark_scheduled, resume_time, steps_to_defer
from delonghi.core.sequences import SEQUENCE_B, SequenceReport
from delonghi.core.steps import StepContext
from delonghi.core.steps.p11_translate import translate_target
from delonghi.worker.context import (
    TranslationRequest,
    WorkerContext,
    job_ids,
    run_each,
    scheduled_steps,
    task_share,
    translation_request,
    worker_context,
)

_LOGGER = logging.getLogger("delonghi.worker.generation")

TRANSLATION_STEP = "P11"


def awaits_generation(job: IngestionJob, book: Book) -> bool:
    """SEQ-02: the document is validated for sequence B, or B failed and may restart."""
    if book.state is DocumentState.GENERATION_SCHEDULED:
        return True
    return book.state is DocumentState.FAILED and job.sequence is SequenceName.B


def _defer(ctx: WorkerContext, job: IngestionJob, book: Book, steps: list[str]) -> SequenceReport:
    scheduled_for = resume_time(ctx.ports.pricing_grid, ctx.ports.clock.now())  # type: ignore[arg-type]
    mark_scheduled(ctx.ports.state_store, job, steps, scheduled_for)  # type: ignore[arg-type]
    _LOGGER.info("deferred %s to %s", steps, scheduled_for)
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

    # NFR-40: the document is bound here, around everything this job does. The work
    # that is not a `Step` — a cover rectification, a deferral, an ad-hoc
    # translation — is journalled outside the orchestrator, so without this the
    # failure of one document would not be findable by its `slug`.
    with log_context(slug=job.slug):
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

        request = translation_request(job, TRANSLATION_STEP)
        if request is not None and targeted == [TRANSLATION_STEP]:
            outcomes = _translate_one_target(ctx, job, request)
        else:
            # GEN-12: a step runs in isolation from the artifacts of the previous ones.
            outcomes = ctx.runner.orchestrator.run_steps(job_id, targeted)
            _LOGGER.info("re-ran %s", targeted)

        # Only regenerate when the targeted work succeeded: a dependent of a `failed`
        # step cannot run anyway (its dependency is unsatisfied), and trying would
        # replace a precise failure with a confusing one.
        if all(outcome.status is not StepStatus.FAILED for outcome in outcomes):
            outcomes += _regenerate_downstream(ctx, job_id, targeted)
        book = store.get_book(job.slug) or book
        return SequenceReport(state=book.state, outcomes=outcomes, alerts=book.validation.alerts)


def _translate_one_target(
    ctx: WorkerContext, job: IngestionJob, request: TranslationRequest
) -> list[StepOutcome]:
    """P11-07: translate the single target that was asked for, not the default ones.

    `translate_target` is a module-level function, not a `Step`, so it cannot go
    through `orchestrator.run_steps` — the CLI's `delonghi translate` builds a
    `StepContext` the same way (`delonghi.cli.commands.translate`).
    """
    step_context = StepContext(
        slug=job.slug,
        version=job.version,
        step_id=TRANSLATION_STEP,
        config=ctx.config,
        ports=ctx.ports,
        prompts=None,
    )
    try:
        # NFR-ML-01: only `fra`/`eng`/`ara` are translatable, so an unexpected code
        # is refused here rather than narrowed by a cast.
        if request.target_lang not in SUPPORTED_LANGUAGES:
            raise UnsupportedLanguageError(f"unsupported language: {request.target_lang!r}")
        translate_target(
            step_context,
            request.node_id,
            request.target_lang,
            request.profile_id or "default",
        )
    except Exception as exc:
        # `except Exception`, like the orchestrator (STEP-07): an untyped failure —
        # a provider's network error, a validation error — would otherwise escape,
        # leave the step `scheduled` with a past date, and be replayed by the
        # Scheduler at every off-peak window.
        _LOGGER.exception("translation of %s failed", request.node_id)
        error = StepError(
            code=exc.code if isinstance(exc, DelonghiError) else UNEXPECTED_ERROR,
            message=str(exc),
            trace=traceback.format_exc(),
        )
        # The step must be recorded `failed`, not left `scheduled`: the Cloud
        # Scheduler resume picks every due `scheduled` step, so a permanently
        # invalid request (an unsupported language, say) would be replayed at every
        # off-peak window, for ever — and the API would keep reporting it as merely
        # planned (STEP-07, SCH-05).
        _mark_step(ctx, job.id, TRANSLATION_STEP, StepStatus.FAILED, error=error)
        return [StepOutcome(step=TRANSLATION_STEP, status=StepStatus.FAILED, error=error)]
    _mark_step(ctx, job.id, TRANSLATION_STEP, StepStatus.DONE)
    _LOGGER.info("translated %s of %s into %s", request.node_id, job.slug, request.target_lang)
    return [StepOutcome(step=TRANSLATION_STEP, status=StepStatus.DONE)]


def _mark_step(
    ctx: WorkerContext,
    job_id: str,
    step_id: str,
    status: StepStatus,
    *,
    error: StepError | None = None,
) -> None:
    """Record a step's outcome: `translate_target` bypasses the orchestrator, which
    would otherwise have written the status itself (STEP-07)."""
    store = ctx.ports.state_store
    job = store.get_job(job_id)
    if job is None:
        return
    now = ctx.ports.clock.now()
    steps = [
        entry.model_copy(
            update={
                "status": status,
                "started_at": now,
                "ended_at": now,
                "scheduled_for": None,
                "error": error,
            }
        )
        if entry.step == step_id
        else entry
        for entry in job.steps
    ]
    store.save_job(job.model_copy(update={"steps": steps}))


def stale_dependents(ctx: WorkerContext, ran: Sequence[str]) -> list[str]:
    """The sequence-B steps whose output a re-run of `ran` makes stale (STEP-09).

    Read from the step graph, not from the statuses: neither path that leads here
    actually sends dependents back to `pending`. `translate_target` bypasses the
    orchestrator altogether, and `run_step` only invalidates dependents when the
    step was *not* `NOT_STARTED` — while a targeted re-run always arrives
    `scheduled`, which is in that set. Relying on `pending` therefore regenerated
    nothing, and left P13 claiming `done` with an export that no longer matched its
    translations.

    Only genuine dependents are returned: P13 depends on P11, P12 does not, so a
    re-translation never re-chunks the document.
    """
    orchestrator = ctx.runner.orchestrator
    targeted = set(ran)
    position = {step: index for index, step in enumerate(SEQUENCE_B)}
    stale = {
        dependent
        for step in targeted
        for dependent in orchestrator.dependents_of(step)
        if dependent in position and dependent not in targeted
    }
    return sorted(stale, key=lambda step: position[step])


def _regenerate_downstream(ctx: WorkerContext, job_id: str, ran: list[str]) -> list[StepOutcome]:
    """Re-run what the targeted steps made stale, so `completed` stays truthful."""
    stale = stale_dependents(ctx, ran)
    if not stale:
        return []
    _LOGGER.info("regenerating %s made stale by %s", stale, ran)
    return ctx.runner.orchestrator.run_steps(job_id, stale)


def main() -> int:
    with worker_context() as ctx:
        share = task_share(job_ids(ctx))
        if not share:
            _LOGGER.warning("no job to generate (DELONGHI_JOB_IDS/DELONGHI_BATCH_ID empty)")
            return 0
        failures = run_each(share, "generation", lambda job_id: generate_or_defer(ctx, job_id))
    return 1 if failures else 0


if __name__ == "__main__":
    configure_logging()
    sys.exit(main())
