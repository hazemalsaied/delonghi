"""Off-peak scheduling for the generation sequence (SCH-03, SCH-04, SCH-05's local
counterpart, ADR-013).

SCH-04's "steps that call a billed-by-window model" is exactly
`delonghi.core.steps.MODEL_STEPS` — reused as-is rather than a separately maintained
list, so this module can never drift from what the steps actually do. Only
DeepSeek's pricing windows matter here: ADR-013's whole premise is DeepSeek's
off-peak discount, and Vertex AI (vision) carries no such window in
`config/pricing.yaml` today.

Scope (confirmed with the user): real, time-aware deferral is wired for sequence B
(`SequenceRunner._start_generation`, the path every `generate`/auto-gated `run`/
`validate --generate` call goes through). Sequence A's own model-calling steps
(P1, P3, P4, P6) are not deferred by this ticket even though `run`/`batch` accept
`--llm-schedule`/`--wait` for CLI-syntax compliance (SPEC.md §11) — a documented,
deliberately deferred gap, not an oversight.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime

from pydantic import JsonValue

from delonghi.core.job_status import with_status
from delonghi.core.models import IngestionJob, StepStatus
from delonghi.core.orchestrator import Orchestrator, StepOutcome
from delonghi.core.ports import StateStore
from delonghi.core.pricing import PricingGrid, is_peak, next_off_peak_start
from delonghi.core.steps import MODEL_STEPS

DEEPSEEK_PROVIDER = "deepseek"


def steps_to_defer(step_ids: Sequence[str]) -> list[str]:
    """SCH-04: the subset of `step_ids` that call a billed-by-window model."""
    return [step_id for step_id in step_ids if step_id in MODEL_STEPS]


def resume_time(
    grid: PricingGrid, now: datetime, *, provider: str = DEEPSEEK_PROVIDER
) -> datetime | None:
    """SCH-03: `None` if `now` is already off-peak; else the next off-peak start."""
    if not is_peak(grid, provider, now):
        return None
    return next_off_peak_start(grid, provider, now)


def mark_scheduled(
    store: StateStore,
    job: IngestionJob,
    step_ids: Sequence[str],
    scheduled_for: datetime,
    *,
    request: dict[str, JsonValue] | None = None,
) -> IngestionJob:
    """SCH-03: move `step_ids` of `job` to `scheduled`, persist, and return the job.

    SCH-10: `request` records what the step was asked to do, so that whoever resumes
    it later — the Cloud Scheduler task, which sees only the job — performs that work
    and not the step's default behaviour.
    """
    by_id = {entry.step: entry for entry in job.steps}
    for step_id in step_ids:
        entry = by_id.get(step_id)
        if entry is not None:
            update: dict[str, object] = {
                "status": StepStatus.SCHEDULED,
                "scheduled_for": scheduled_for,
            }
            if request is not None:
                update["request"] = request
            by_id[step_id] = entry.model_copy(update=update)
    job = job.model_copy(update={"steps": [by_id[entry.step] for entry in job.steps]})
    store.save_job(with_status(job))
    return job


def due_scheduled_steps(job: IngestionJob, now: datetime) -> list[str]:
    """Steps `scheduled` whose `scheduled_for` has passed."""
    return [
        entry.step
        for entry in job.steps
        if entry.status is StepStatus.SCHEDULED
        and entry.scheduled_for is not None
        and entry.scheduled_for <= now
    ]


# Known limitation (T-058): this resume runs the steps through the orchestrator, so a
# step carrying a `request` is run with its own default behaviour instead. Today that
# only concerns a cover rectification, which `worker.analysis._rectify_cover` applies
# because `CoverStep` ignores `JobStep.request` — a resume picking up that same step
# would re-derive the default cover and lose what the person chose (SCH-10). Latent
# while no cloud caller reaches this function; see `docs/tasks/T-058.md`.
def resume_scheduled(
    now: datetime, store: StateStore, orchestrator: Orchestrator
) -> dict[str, list[StepOutcome]]:
    """SCH-05's local counterpart: run every due `scheduled` step of every job. In the
    cloud, a Cloud Scheduler task calls this at the start of each off-peak window
    (SCH-05 itself). Locally, nothing calls this today: `delonghi generate --wait`
    sleeps the clock and then calls `SequenceRunner.run_generation` directly instead
    (which also transitions `Book.state`, unlike this function — see below), not this
    function. This function only runs the due `JobStep`s through the orchestrator; it
    never transitions `Book.state` itself, so a caller whose due steps finish all of
    sequence B would leave the document stuck at `GENERATION_SCHEDULED` instead of
    `COMPLETED`/`FAILED`. The future worker ticket (SCH-05's cloud trigger) must either
    call `SequenceRunner._generate`/`run_generation` instead of this function, or add
    the matching `Book.state` transition itself after resuming.
    """
    results: dict[str, list[StepOutcome]] = {}
    for job in store.list_jobs():
        due = due_scheduled_steps(job, now)
        if due:
            results[job.id] = orchestrator.run_steps(job.id, due)
    return results
