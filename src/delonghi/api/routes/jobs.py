"""`POST /jobs`, `GET /jobs/{id}`, `GET /books/{slug}/jobs`, `POST /jobs/{id}/run-now`
(ARCH-40, ROLE-03, SCH-08, SEQ-16).

ARCH-40/ARCH-06: these routes only write state and publish an event; the worker
runs the steps. `create_job` is shared with `batches.py` and `requests.py`.

`GET /books/{slug}/jobs` (SEQ-16) is the route that makes a `job_id` discoverable: it
only ever appeared in the response of `POST /jobs` (or `BatchCreated.jobs[]`), lost as
soon as the launch screen was left, so UI-20's tracking screen was unreachable without
it. `StateStore.list_jobs` already accepts `slug=` (ARCH-21), so no port change.
"""

from __future__ import annotations

import hashlib
import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, JsonValue

from delonghi.api.auth import get_deps
from delonghi.api.permissions import require_role
from delonghi.api.routes.admin_config import resolve_config
from delonghi.api.routes.books import visible_book
from delonghi.core.config import resolve_llm_schedule
from delonghi.core.errors import DuplicateDocumentError, JobNotFoundError, PdfTooLargeError
from delonghi.core.events import INGESTION_REQUESTED
from delonghi.core.job_status import with_status
from delonghi.core.models import (
    Book,
    IngestionJob,
    JobMode,
    JobStep,
    LlmSchedule,
    ReviewGate,
    Sequence,
    StepStatus,
    User,
)
from delonghi.core.models.enums import Role
from delonghi.core.naming import find_duplicate, make_slug, usable_xmp_title
from delonghi.core.paths import source_pdf
from delonghi.core.pdf_metadata import xmp_title
from delonghi.core.ports import Event
from delonghi.core.scheduling import mark_scheduled
from delonghi.core.steps import SEQUENCE_A, SEQUENCE_B

router = APIRouter(tags=["jobs"])

_MIB = 1024 * 1024


class JobRequest(BaseModel):
    upload_uri: str
    original_filename: str
    preset: str | None = None
    config: dict[str, JsonValue] = {}
    llm_schedule: LlmSchedule | None = None
    review_gate: ReviewGate | None = None
    """`None` lets the resolved configuration decide (SCH-07, CFG-02)."""


class JobCreated(BaseModel):
    job_id: str
    slug: str
    state: str


def visible_job(deps: Any, job_id: str, user: User) -> IngestionJob:
    """The job, if the caller owns it or is an `admin` (ROLE-13); else `JobNotFoundError`.

    The status served is the one **derived** from the steps (`core.job_status`), not the
    stored field: the §12 describes this route as « Statut d'un job et de ses étapes », and
    a stored value that a crash or an older version left behind would announce `pending`
    for a document finished long ago. The derivation reads the steps, which record every
    status change (STEP-05).
    """
    job = deps.state_store.get_job(job_id)
    if job is None or (job.user_id != user.id and user.role is not Role.ADMIN):
        raise JobNotFoundError(f"no job {job_id!r}")
    return with_status(job)


def latest_job_for(deps: Any, slug: str) -> IngestionJob | None:
    """The most recently created job of a document."""
    jobs = sorted(deps.state_store.list_jobs(slug=slug), key=lambda job: job.created_at)
    return jobs[-1] if jobs else None


def create_job(
    deps: Any,
    *,
    owner_id: str,
    upload_uri: str,
    original_filename: str,
    mode: JobMode,
    preset: str | None = None,
    override: dict[str, JsonValue] | None = None,
    llm_schedule: LlmSchedule | None = None,
    review_gate: ReviewGate | None = None,
    batch_id: str | None = None,
) -> IngestionJob:
    """Create the document and its job, then publish `ingestion.requested` (ARCH-40).

    No pipeline step runs in the request cycle (ARCH-06): this only registers the
    upload under `runs/{slug}/source.pdf`, where every step reads it from (P0-02),
    and records the resolved configuration. P0 still does the real diagnosis —
    page count, encryption, languages — when the worker starts.
    """
    config = resolve_config(deps, preset=preset, override=override)
    data = deps.storage.read(upload_uri)
    limit = config.limits.max_upload_mb * _MIB
    if len(data) > limit:
        raise PdfTooLargeError(
            f"{original_filename} is {len(data) / _MIB:.1f} MiB, above the "
            f"{config.limits.max_upload_mb} MiB limit"
        )

    sha256 = hashlib.sha256(data).hexdigest()
    duplicate = find_duplicate(deps.state_store, owner_id=owner_id, sha256=sha256)
    if duplicate is not None:
        raise DuplicateDocumentError(
            f"{owner_id} already owns this file as {duplicate.slug}", slug=duplicate.slug
        )

    # NAM-01/NAM-02: the same inputs as `p0_ingest.ingest_pdf`, so a file registered
    # through the API and the same file registered through the CLI get one slug.
    document = deps.pdf_reader.open(data)
    try:
        title = usable_xmp_title(xmp_title(document.xmp()))
    finally:
        document.close()

    slug = make_slug(filename=original_filename, sha256=sha256, xmp_title=title)
    book = Book(slug=slug, sha256=sha256, original_filename=original_filename, owner_id=owner_id)
    job = IngestionJob(
        id=uuid.uuid4().hex,
        slug=slug,
        version=book.current_version,
        user_id=owner_id,
        mode=mode,
        batch_id=batch_id,
        config=config.model_dump(mode="json"),
        llm_schedule=llm_schedule or resolve_llm_schedule(config.scheduling.llm_schedule, mode),
        review_gate=review_gate or config.review.review_gate,
        status=StepStatus.PENDING,
        sequence=Sequence.A,
        steps=[JobStep(step=step) for step in (*SEQUENCE_A, *SEQUENCE_B)],
        created_at=deps.clock.now(),
    )
    # P0-02: every step reads the source from `runs/{slug}/source.pdf`.
    deps.storage.write(source_pdf(slug), data)
    deps.state_store.save_book(book)
    deps.state_store.save_job(job)
    deps.event_publisher.publish(
        Event(
            event=INGESTION_REQUESTED,
            slug=slug,
            version=job.version,
            timestamp=deps.clock.now(),
            payload={"job_id": job.id},
        )
    )
    return job


@router.post("/jobs", status_code=201)
def start_job(
    body: JobRequest,
    user: User = Depends(require_role(Role.ONESHOT)),
    deps: Any = Depends(get_deps),
) -> JobCreated:
    job = create_job(
        deps,
        owner_id=user.id,
        upload_uri=body.upload_uri,
        original_filename=body.original_filename,
        mode=JobMode.ONESHOT,
        preset=body.preset,
        override=body.config,
        llm_schedule=body.llm_schedule,
        review_gate=body.review_gate,
    )
    return JobCreated(job_id=job.id, slug=job.slug, state=job.status.value)


@router.get("/books/{slug}/jobs")
def list_document_jobs(
    slug: str,
    user: User = Depends(require_role(Role.TESTER)),
    deps: Any = Depends(get_deps),
) -> list[IngestionJob]:
    """SEQ-16: a document's jobs, most recent first, with the derived status (SEQ-15).

    Visibility follows the document, not the job: `visible_book` is the read rule
    (ROLE-13) every other document route uses, so a document invisible to the caller
    raises `DocumentNotFoundError` (404) rather than revealing that it exists. A
    document can have been ingested more than once (NAM-12): there is no job on
    `Book` to read instead, and this is exactly the gap SEQ-13 closed for batches.
    """
    visible_book(deps, slug, user)
    jobs = deps.state_store.list_jobs(slug=slug)
    return sorted((with_status(job) for job in jobs), key=lambda job: job.created_at, reverse=True)


@router.get("/jobs/{job_id}")
def get_job(
    job_id: str,
    user: User = Depends(require_role(Role.TESTER)),
    deps: Any = Depends(get_deps),
) -> IngestionJob:
    return visible_job(deps, job_id, user)


@router.post("/jobs/{job_id}/run-now")
def run_now(
    job_id: str,
    user: User = Depends(require_role(Role.BATCH)),
    deps: Any = Depends(get_deps),
) -> IngestionJob:
    """SCH-08: bring every `scheduled` step back to now so the next worker run picks it up.

    The steps keep their `scheduled` status: only their due time changes, and the
    worker — not this request — runs them (ARCH-06, ARCH-44).

    Known interaction: a document validated through `POST /books/{slug}/validate`
    has no `scheduled` step yet, because the API leaves the off-peak decision to
    the worker (it alone holds the pricing grid). Between that validation and the
    worker's first pass, this route therefore has nothing to bring forward and is a
    no-op. It only bites once the worker has deferred steps — which is when a user
    actually wants to jump the off-peak queue.
    """
    job = visible_job(deps, job_id, user)
    now: datetime = deps.clock.now()
    due = [entry.step for entry in job.steps if entry.status is StepStatus.SCHEDULED]
    return mark_scheduled(deps.state_store, job, due, now)
