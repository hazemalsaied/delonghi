"""The status of a job, derived from the status of its steps (SEQ-14, SEQ-15).

`IngestionJob.status` used to be set to `pending` at creation and never moved: the
route the §12 describes as « Statut d'un job et de ses étapes » answered `pending` for
documents finished weeks earlier, and `StateStore.list_jobs(status=…)` — with its
indexed column — could only return everything or nothing.

**Derived, not transitioned.** The steps already carry the truth, step by step
(STEP-05), and a second place recording the same progress is a second place to
disagree with the first. So the status is computed here, by one function, from the
steps of the job's current sequence; the stored field is refreshed whenever the core
saves the job, which keeps the store's filter meaningful, and readers take the derived
value, so a stale stored value cannot lie.

**Only the current sequence.** A job that finished sequence A and moved to B has
every A step `done` and nothing of B started: reporting `done` would announce a
generation that has not produced a line.

**A failure dominates.** It is the one thing somebody is looking for, and the steps
after it will not run anyway.

**`skipped` does not hold a job back.** A step disabled by configuration (§5.2) — P4
and P6 for an article — is not pending work. A job whose every step is skipped is
`done`: there is nothing to do, and `pending` for ever is the defect this fixes. SEQ-14
asks the same of `review`; see the note below.

SEQ-14 and SEQ-15 (spec 1.19.0, DEC-34 and ADR-034) carry this, with one difference
still to settle: SEQ-14 counts a `review` step as finished — §5.1 defines it as done and
waiting for a human — while the derivation below treats it as work in progress, so a
sequence A ending with P4 at `review` (TOC_NOT_FOUND, P4-08) reads `running`. T-065
aligns the two, along with the related defect that STEP-06 holds a `review` dependency
against the next step.
"""

from __future__ import annotations

from delonghi.core.models import IngestionJob, StepStatus
from delonghi.core.models import Sequence as SequenceName
from delonghi.core.steps import SEQUENCE_A, SEQUENCE_B

__all__ = ["job_status", "with_status"]

_FINISHED = frozenset({StepStatus.DONE, StepStatus.SKIPPED})


def job_status(job: IngestionJob) -> StepStatus:
    """The status of `job`, derived from the steps of its current sequence."""
    sequence = SEQUENCE_A if job.sequence is SequenceName.A else SEQUENCE_B
    statuses = {entry.status for entry in job.steps if entry.step in sequence}
    if not statuses:
        # Nothing of this sequence is carried yet: the job has not entered it.
        return StepStatus.PENDING
    if StepStatus.FAILED in statuses:
        return StepStatus.FAILED
    if StepStatus.RUNNING in statuses:
        return StepStatus.RUNNING
    if StepStatus.SCHEDULED in statuses:
        return StepStatus.SCHEDULED
    if statuses <= _FINISHED:
        return StepStatus.DONE
    # Some step is done and none is pending work in progress: the sequence is under
    # way, which `pending` would deny.
    return StepStatus.RUNNING if StepStatus.DONE in statuses else StepStatus.PENDING


def with_status(job: IngestionJob) -> IngestionJob:
    """`job` with its stored `status` refreshed, for `list_jobs(status=…)`.

    Called on the way to `StateStore.save_job`, so the indexed column follows the
    steps. The stored value is a cache of the derivation, never a second source: every
    reader derives.
    """
    derived = job_status(job)
    return job if job.status is derived else job.model_copy(update={"status": derived})
