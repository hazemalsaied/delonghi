"""Step orchestrator: statuses, dependencies, errors and invalidation (§5).

- STEP-05: every status change is saved in the `StateStore`, inside the job's steps.
- STEP-06: a step whose dependencies are not `done` or `skipped` is refused.
- STEP-07: an exception marks the step `failed` with code, message and trace;
  a batch carries on with its other documents.
- STEP-09: re-running a step resets its direct and indirect dependents to `pending`.
- USE-06: with a `QuotaGuard`, a model-calling step over the monthly cost quota fails
  with `QUOTA_EXCEEDED`.

Sequences A and B, scheduling (T2) and the review gate come with the next tickets.
Retries (STEP-08) wrap provider calls inside adapters: see `delonghi.core.retry`.
"""

from __future__ import annotations

import traceback
from collections.abc import Iterable, Mapping, Sequence

from pydantic import Field as PydanticField

from delonghi.core.config import PipelineConfig
from delonghi.core.container import Ports
from delonghi.core.errors import (
    DelonghiError,
    DependencyNotSatisfiedError,
    JobNotFoundError,
    UnknownStepError,
)
from delonghi.core.job_status import with_status
from delonghi.core.logging import log_context
from delonghi.core.models import IngestionJob, JobStep, StepError, StepStatus
from delonghi.core.models.base import CoreModel
from delonghi.core.prompts import PromptRegistry
from delonghi.core.steps import MODEL_STEPS, Step, StepContext
from delonghi.core.usage import QuotaGuard

SATISFIED = frozenset({StepStatus.DONE, StepStatus.SKIPPED})
NOT_STARTED = frozenset({StepStatus.PENDING, StepStatus.SCHEDULED})
UNEXPECTED_ERROR = "UNEXPECTED_ERROR"


class StepOutcome(CoreModel):
    step: str
    status: StepStatus
    artifacts: list[str] = PydanticField(default_factory=list)
    error: StepError | None = None


class Orchestrator:
    def __init__(
        self,
        *,
        ports: Ports,
        config: PipelineConfig,
        steps: Iterable[Step],
        prompts: PromptRegistry | None = None,
        quota_guard: QuotaGuard | None = None,
    ) -> None:
        self.ports = ports
        self.quota_guard = quota_guard
        self.config = config
        self.prompts = prompts
        self.steps: dict[str, Step] = {}
        for step in steps:
            if step.id in self.steps:
                raise ValueError(f"duplicate step id: {step.id}")
            self.steps[step.id] = step
        for step in self.steps.values():
            missing = [dep for dep in step.depends_on if dep not in self.steps]
            if missing:
                raise UnknownStepError(
                    f"{step.id} depends on unknown step(s): {', '.join(missing)}"
                )
        self._dependents = _transitive_dependents(self.steps)

    # --- public API ------------------------------------------------------------------------------

    def dependents_of(self, step_id: str) -> list[str]:
        """Every step that depends on `step_id`, directly or not (STEP-09).

        Exposed because a caller that re-runs one step outside the sequence — the
        generation worker honouring an ad-hoc translation — must regenerate what it
        made stale, and the graph is the only truthful source for that.
        """
        return list(self._dependents.get(step_id, ()))

    def run_step(self, job_id: str, step_id: str) -> StepOutcome:
        """Run one step of a job (GEN-12). Raises if the job, step or dependencies are not ready."""
        step = self._step(step_id)
        job = self.load_job(job_id)
        entry = _entry(job, step_id)
        unmet = [dep for dep in step.depends_on if _status_of(job, dep) not in SATISFIED]
        if unmet:
            raise DependencyNotSatisfiedError(
                f"{step_id} cannot run for job {job_id}: "
                + ", ".join(f"{dep} is {_status_of(job, dep) or 'absent'}" for dep in unmet)
            )

        now = self.ports.clock.now()
        if entry.status not in NOT_STARTED:
            self._invalidate_dependents(job, step_id)
        _replace(
            job,
            entry.model_copy(
                update={
                    "status": StepStatus.RUNNING,
                    "started_at": now,
                    "ended_at": None,
                    "error": None,
                    "artifact_uris": [],
                }
            ),
        )
        self.ports.state_store.save_job(with_status(job))

        context = StepContext(
            slug=job.slug,
            version=job.version,
            step_id=step_id,
            config=self.config,
            ports=self.ports,
            prompts=self.prompts,
        )
        # NFR-40: the four fields are bound here and nowhere else — this is the only
        # place where the document, its version, the job and the step are all known.
        # Everything the step logs, including the libraries it calls, inherits them,
        # and the quota refusal below is logged with them too.
        try:
            with log_context(slug=job.slug, version=job.version, job_id=job.id, step=step_id):
                if self.quota_guard is not None and step_id in MODEL_STEPS:
                    self.quota_guard.check_cost(job.user_id, now=self.ports.clock.now())
                result = step.run(context)
        except Exception as exc:
            error = StepError(
                code=exc.code if isinstance(exc, DelonghiError) else UNEXPECTED_ERROR,
                message=str(exc),
                trace=traceback.format_exc(),
            )
            outcome = StepOutcome(step=step_id, status=StepStatus.FAILED, error=error)
        else:
            outcome = StepOutcome(step=step_id, status=result.status, artifacts=result.artifacts)

        _replace(
            job,
            _entry(job, step_id).model_copy(
                update={
                    "status": outcome.status,
                    "ended_at": self.ports.clock.now(),
                    "error": outcome.error,
                    "artifact_uris": outcome.artifacts,
                }
            ),
        )
        self.ports.state_store.save_job(with_status(job))
        return outcome

    def run_steps(self, job_id: str, step_ids: Sequence[str]) -> list[StepOutcome]:
        """Run steps in order for one document, stopping at the first failure."""
        outcomes: list[StepOutcome] = []
        for step_id in step_ids:
            outcome = self.run_step(job_id, step_id)
            outcomes.append(outcome)
            if outcome.status is StepStatus.FAILED:
                break
        return outcomes

    def run_batch(
        self, job_ids: Sequence[str], step_ids: Sequence[str]
    ) -> dict[str, list[StepOutcome]]:
        """Run the same steps for several documents; one failure never stops the others (STEP-07).

        Steps that cannot start (missing job, unmet dependency, store outage) are reported
        as `failed` outcomes for the step concerned; the document's remaining steps are not run.
        """
        results: dict[str, list[StepOutcome]] = {}
        for job_id in job_ids:
            outcomes: list[StepOutcome] = []
            for step_id in step_ids:
                try:
                    outcome = self.run_step(job_id, step_id)
                except Exception as exc:
                    code = exc.code if isinstance(exc, DelonghiError) else UNEXPECTED_ERROR
                    error = StepError(code=code, message=str(exc), trace=traceback.format_exc())
                    outcome = StepOutcome(step=step_id, status=StepStatus.FAILED, error=error)
                outcomes.append(outcome)
                if outcome.status is StepStatus.FAILED:
                    break
            results[job_id] = outcomes
        return results

    # --- internals -------------------------------------------------------------------------------

    def _step(self, step_id: str) -> Step:
        try:
            return self.steps[step_id]
        except KeyError:
            raise UnknownStepError(f"unknown step: {step_id}") from None

    def load_job(self, job_id: str) -> IngestionJob:
        """The job, or `JobNotFoundError`."""
        job = self.ports.state_store.get_job(job_id)
        if job is None:
            raise JobNotFoundError(f"no job {job_id}")
        return job

    def _invalidate_dependents(self, job: IngestionJob, step_id: str) -> None:
        """Reset dependents to `pending`. `skipped` steps (disabled by configuration) stay skipped."""
        for dependent in self._dependents.get(step_id, ()):
            entry = next((s for s in job.steps if s.step == dependent), None)
            if entry is not None and entry.status not in (StepStatus.PENDING, StepStatus.SKIPPED):
                _replace(job, JobStep(step=dependent))


def _transitive_dependents(steps: Mapping[str, Step]) -> dict[str, list[str]]:
    direct: dict[str, set[str]] = {step_id: set() for step_id in steps}
    for step in steps.values():
        for dep in step.depends_on:
            direct[dep].add(step.id)
    result: dict[str, list[str]] = {}
    for step_id in steps:
        seen: set[str] = set()
        stack = list(direct[step_id])
        while stack:
            current = stack.pop()
            if current not in seen:
                seen.add(current)
                stack.extend(direct[current])
        result[step_id] = sorted(seen)
    return result


def _status_of(job: IngestionJob, step_id: str) -> StepStatus | None:
    return next((s.status for s in job.steps if s.step == step_id), None)


def _entry(job: IngestionJob, step_id: str) -> JobStep:
    entry = next((s for s in job.steps if s.step == step_id), None)
    if entry is None:
        raise UnknownStepError(f"step {step_id} is not part of job {job.id}")
    return entry


def _replace(job: IngestionJob, entry: JobStep) -> None:
    job.steps = [entry if s.step == entry.step else s for s in job.steps]
