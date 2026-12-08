"""Cloud Scheduler target: resume the `scheduled` steps (SCH-05, ARCH-44).

Invoked at the start of each off-peak window on the `worker-generation` job only
(the scheduler never targets `worker-analysis`, see `infra/modules/scheduler`).

It deliberately does **not** call `delonghi.core.scheduling.resume_scheduled`: that
helper runs the due steps through the orchestrator without transitioning
`Book.state`, so a document whose sequence B finished would stay stuck at
`generation_scheduled` instead of reaching `completed`. Its own docstring asks the
cloud trigger to go through `SequenceRunner.run_generation` instead.

Resuming goes through `generation.generate_or_defer`, the same dispatch the
generation job uses, so a deferred sequence B and a deferred single step (an ad-hoc
translation, `POST /books/{slug}/translations`) are both resumed correctly — the
first with its state transitions, the second without touching a document that is
already `completed`.
"""

from __future__ import annotations

import logging
import sys

from delonghi.core.logging import configure_logging
from delonghi.core.scheduling import due_scheduled_steps
from delonghi.worker.context import WorkerContext, run_each, task_share, worker_context
from delonghi.worker.generation import generate_or_defer

_LOGGER = logging.getLogger("delonghi.worker.resume")


def due_job_ids(ctx: WorkerContext) -> list[str]:
    """Jobs with at least one `scheduled` step whose time has come (SCH-05)."""
    now = ctx.ports.clock.now()
    return sorted(
        job.id for job in ctx.ports.state_store.list_jobs() if due_scheduled_steps(job, now)
    )


def main() -> int:
    with worker_context() as ctx:
        share = task_share(due_job_ids(ctx))
        if not share:
            _LOGGER.info("no scheduled step is due")
            return 0
        failures = run_each(share, "resume", lambda job_id: generate_or_defer(ctx, job_id))
    return 1 if failures else 0


if __name__ == "__main__":
    configure_logging()
    sys.exit(main())
