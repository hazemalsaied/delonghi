"""Shared assembly and task-sharding for the Cloud Run Jobs (ARCH-07, ARCH-41, ARCH-42).

The three entry points (`analysis`, `generation`, `resume`) differ only in what they
do with a job id; everything else — building the GCP ports, registering the steps,
flushing the tracer (OBS-12) — is identical and lives here.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass

from delonghi.adapters.registry import gcp_runtime
from delonghi.core.config import PipelineConfig
from delonghi.core.container import Ports
from delonghi.core.logging import log_context
from delonghi.core.models import CoverRectification, DocumentState, IngestionJob, StepStatus
from delonghi.core.orchestrator import Orchestrator
from delonghi.core.sequences import SequenceRunner
from delonghi.core.steps import REGISTRY
from delonghi.core.tracing import flushing

_LOGGER = logging.getLogger("delonghi.worker")


@dataclass(frozen=True)
class WorkerContext:
    config: PipelineConfig
    ports: Ports
    runner: SequenceRunner
    project_id: str


@contextmanager
def worker_context() -> Iterator[WorkerContext]:
    """The core wired onto the GCP adapters, with the tracer flushed on the way out.

    OBS-12: `flushing` runs `Tracer.flush()` in a `finally`, so a job that fails
    still ships its observations before the container stops.
    """
    runtime = gcp_runtime()
    orchestrator = Orchestrator(ports=runtime.ports, config=runtime.config, steps=REGISTRY.values())
    with flushing(runtime.ports.tracer):
        yield WorkerContext(
            config=runtime.config,
            ports=runtime.ports,
            runner=SequenceRunner(orchestrator),
            project_id=runtime.project_id,
        )


def task_share(items: Sequence[str]) -> list[str]:
    """ARCH-42: the items this Cloud Run task owns, one task per document.

    Cloud Run Jobs numbers its tasks with `CLOUD_RUN_TASK_INDEX` out of
    `CLOUD_RUN_TASK_COUNT`. With one task per document the share is a single
    document; with fewer tasks than documents the stride spreads the rest evenly,
    so no document is processed twice and none is dropped.
    """
    index = _int_env("CLOUD_RUN_TASK_INDEX", 0)
    count = max(_int_env("CLOUD_RUN_TASK_COUNT", 1), 1)
    if not 0 <= index < count:
        raise ValueError(f"CLOUD_RUN_TASK_INDEX={index} outside of 0..{count - 1}")
    return [item for position, item in enumerate(items) if position % count == index]


@dataclass(frozen=True)
class TranslationRequest:
    """P11-07: the single target an ad-hoc translation asked for.

    Persisted on the `JobStep` by the API (SCH-10): a Cloud Run Job never sees the
    event payload, and a deferred step is resumed by Cloud Scheduler, which knows
    nothing of the original request either.
    """

    node_id: str
    target_lang: str
    profile_id: str | None = None


def translation_request(job: IngestionJob, step_id: str) -> TranslationRequest | None:
    """SCH-10: the request persisted on `step_id`, if it carries one.

    Read from the job rather than from the environment, so a step deferred to the
    next off-peak window (SCH-03) is resumed by Cloud Scheduler with the parameters
    that were asked for — the resume sees the job, never the original HTTP call.
    """
    entry = next((s for s in job.steps if s.step == step_id), None)
    if entry is None or not entry.request:
        return None
    node_id = entry.request.get("node_id")
    target_lang = entry.request.get("target_lang")
    if not isinstance(node_id, str) or not isinstance(target_lang, str):
        return None
    profile = entry.request.get("profile_id")
    return TranslationRequest(
        node_id=node_id,
        target_lang=target_lang,
        profile_id=profile if isinstance(profile, str) and profile else None,
    )


def job_ids(ctx: WorkerContext) -> list[str]:
    """The jobs this invocation must handle, from `DELONGHI_JOB_IDS` or `DELONGHI_BATCH_ID`.

    A batch is expanded here rather than by the caller, so Cloud Run can start N
    tasks on the same batch and let each one pick its own share (ARCH-42).
    """
    explicit = os.environ.get("DELONGHI_JOB_IDS", "").strip()
    if explicit:
        return [item.strip() for item in explicit.split(",") if item.strip()]

    batch_id = os.environ.get("DELONGHI_BATCH_ID", "").strip()
    if not batch_id:
        return []
    jobs = ctx.ports.state_store.list_jobs()
    return sorted(job.id for job in jobs if job.batch_id == batch_id)


def run_each(ids: Sequence[str], action: str, run: object) -> int:
    """Run `run(job_id)` over `ids`, logging each outcome; returns the failure count.

    One document's failure must not abandon the others of the same batch, so each is
    isolated: the step error is already recorded on the job (STEP-07).

    A document left `failed` counts as a failure even though nothing was raised: a
    step records its error and returns (STEP-07), so without this the Cloud Run task
    would exit 0 and the failure would be invisible to the platform's retries and
    alerting. The caller turns a non-zero count into a non-zero exit code.
    """
    failures = 0
    for job_id in ids:
        # NFR-40: the job is bound here, not only inside `run_step`. The line that
        # matters most — the failure of one document of a batch — is emitted outside any
        # step, and a `job_id` interpolated into the message text is not queryable.
        with log_context(job_id=job_id):
            try:
                report = run(job_id)  # type: ignore[operator]
                _LOGGER.info("%s -> %s", action, report.state.value)
                # A targeted re-run never touches `Book.state`, so the document stays
                # `completed` and only the step outcome carries the failure.
                step_failed = any(o.status is StepStatus.FAILED for o in report.outcomes)
                if report.state is DocumentState.FAILED or step_failed:
                    failures += 1
            except Exception:
                failures += 1
                _LOGGER.exception("%s failed", action)
    return failures


def _int_env(name: str, default: int) -> int:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer, got {raw!r}") from exc


def scheduled_steps(job: IngestionJob) -> list[str]:
    """Steps the API or a previous deferral left `scheduled`, in sequence order.

    Shared by both workers: the API marks what it wants run and publishes an event,
    and whichever worker wakes up reads the marks off the job (SCH-10).
    """
    return [entry.step for entry in job.steps if entry.status is StepStatus.SCHEDULED]


def cover_request(job: IngestionJob, step_id: str) -> CoverRectification | None:
    """P2-04, SCH-10: the cover rectification persisted on `step_id`, if it carries one.

    Same reasoning as `translation_request`: `cover_ops.rectify` is not a `Step`, so the
    operation the person chose cannot be inferred from the job — it has to be carried on
    the step itself.
    """
    entry = next((s for s in job.steps if s.step == step_id), None)
    if entry is None or not entry.request:
        return None
    if "operation" not in entry.request:
        return None
    return CoverRectification.model_validate(entry.request)
