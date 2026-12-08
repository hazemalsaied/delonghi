"""`/batches`: launch a batch, read it, validate several of its documents at once.

`POST /batches`, `GET /batches`, `GET /batches/{id}`, `POST /batches/{id}/validate`
(ROLE-04, SEQ-10, SEQ-13, ARCH-40).

**A batch is not a persisted entity** (SEQ-13). It is a `batch_id` shared by one job per
document (ARCH-42), so both read routes derive everything from `list_jobs()`. Nothing
carries a `batch_id` on the `Book`: that would be a second source of truth for the same
fact, which a re-ingestion in a new version (NAM-12) would be enough to put out of step.

The two reads exist because without them the batch review of UI-22 has no data at all:
`POST /batches/{id}/validate` needs a `batch_id` that, before SEQ-13, was known only
from the response of `POST /batches` — lost as soon as the user left the launch screen.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, JsonValue

from delonghi.api.auth import get_deps
from delonghi.api.errors import APIError
from delonghi.api.permissions import require_role
from delonghi.api.routes.books import owned_book
from delonghi.api.routes.jobs import create_job
from delonghi.api.routes.review import validate_document
from delonghi.core.errors import DocumentNotFoundError, InvalidStateTransitionError
from delonghi.core.models import (
    Book,
    DocumentState,
    IngestionJob,
    JobMode,
    LlmSchedule,
    QualityAlert,
    ReviewGate,
    User,
)
from delonghi.core.models.enums import Role

router = APIRouter(tags=["batches"])


class BatchItem(BaseModel):
    upload_uri: str
    original_filename: str


class BatchRequest(BaseModel):
    items: list[BatchItem]
    preset: str | None = None
    config: dict[str, JsonValue] = {}
    llm_schedule: LlmSchedule | None = None
    review_gate: ReviewGate | None = None
    """`None` lets the resolved configuration decide: `off_peak` for a batch (SCH-07)."""


class BatchJob(BaseModel):
    job_id: str
    slug: str


class BatchCreated(BaseModel):
    batch_id: str
    jobs: list[BatchJob]


class BatchValidateRequest(BaseModel):
    slugs: list[str]
    changed: list[str] = []


class BatchValidated(BaseModel):
    validated: list[str]


class BatchSummary(BaseModel):
    """One line of `GET /batches` (SEQ-13).

    `awaiting_validation` is not a nicety: SEQ-10 makes every document of a batch wait
    for its own validation, so without that count one would have to open each batch to
    find the one that is actually waiting for something.
    """

    batch_id: str
    documents: int
    awaiting_validation: int
    created_at: datetime


class BatchDocument(BaseModel):
    """One document of a batch, with what the grouped review needs to decide (SEQ-13).

    The state says which one is waiting; the alerts say what the person must have read
    before validating (SEQ-10, « après consultation de leurs alertes »). The original
    file name comes along because a slug is not readable.
    """

    slug: str
    original_filename: str
    state: DocumentState
    alerts: list[QualityAlert]


class BatchView(BaseModel):
    batch_id: str
    documents: list[BatchDocument]


def _book(deps: Any, slug: str) -> Book | None:
    book: Book | None = deps.state_store.get_book(slug)
    return book


def _count_awaiting(deps: Any, jobs: list[IngestionJob]) -> int:
    """How many documents of these jobs are waiting for their validation (SEQ-10)."""
    awaiting = 0
    for job in jobs:
        book = _book(deps, job.slug)
        if book is not None and book.state is DocumentState.AWAITING_VALIDATION:
            awaiting += 1
    return awaiting


def _visible_jobs(deps: Any, user: User) -> list[IngestionJob]:
    """The jobs of a batch the caller may see: their own, or all for an `admin` (ROLE-13)."""
    jobs = [job for job in deps.state_store.list_jobs() if job.batch_id is not None]
    if user.role is Role.ADMIN:
        return jobs
    return [job for job in jobs if job.user_id == user.id]


def _batch_jobs_or_404(deps: Any, batch_id: str, user: User) -> list[IngestionJob]:
    """The jobs of one batch, or 404.

    A batch belonging to someone else is **not found** rather than forbidden: a 403
    would reveal that this `batch_id` exists, which is exactly what the access
    restriction protects. Same convention as `visible_book` and `owned_book`.
    """
    jobs = [job for job in _visible_jobs(deps, user) if job.batch_id == batch_id]
    if not jobs:
        raise APIError(404, "BATCH_NOT_FOUND", f"no batch {batch_id!r}")
    return jobs


@router.post("/batches", status_code=201)
def start_batch(
    body: BatchRequest,
    user: User = Depends(require_role(Role.BATCH)),
    deps: Any = Depends(get_deps),
) -> BatchCreated:
    """ARCH-42: one job per document, all sharing a `batch_id`; the worker runs them."""
    batch_id = uuid.uuid4().hex
    jobs = [
        create_job(
            deps,
            owner_id=user.id,
            upload_uri=item.upload_uri,
            original_filename=item.original_filename,
            mode=JobMode.BATCH,
            preset=body.preset,
            override=body.config,
            llm_schedule=body.llm_schedule,
            review_gate=body.review_gate,
            batch_id=batch_id,
        )
        for item in body.items
    ]
    return BatchCreated(
        batch_id=batch_id, jobs=[BatchJob(job_id=job.id, slug=job.slug) for job in jobs]
    )


@router.get("/batches")
def list_batches(
    user: User = Depends(require_role(Role.BATCH)),
    deps: Any = Depends(get_deps),
) -> list[BatchSummary]:
    """SEQ-13: the caller's batches, most recent first; all of them for an `admin`."""
    by_batch: dict[str, list[IngestionJob]] = {}
    for job in _visible_jobs(deps, user):
        # `batch_id is not None` is guaranteed by `_visible_jobs`; a one-shot job forms
        # no batch, not even an anonymous batch of one document (SEQ-13).
        by_batch.setdefault(str(job.batch_id), []).append(job)

    summaries = [
        BatchSummary(
            batch_id=batch_id,
            documents=len(jobs),
            awaiting_validation=_count_awaiting(deps, jobs),
            # A batch has no date of its own, not being persisted: its date is that of
            # its oldest job — when the lot was launched, not when its last job was made.
            created_at=min(job.created_at for job in jobs),
        )
        for batch_id, jobs in by_batch.items()
    ]
    # Le plus récent d'abord. L'identifiant départage deux lots lancés au même instant :
    # l'ordre de `list_jobs()` n'est pas spécifié par le port, et il ne l'est pas du tout
    # pour l'adaptateur Firestore — une liste dont l'ordre dépend de l'adaptateur rendrait
    # l'écran différent en local et en production.
    return sorted(
        summaries, key=lambda summary: (summary.created_at, summary.batch_id), reverse=True
    )


@router.get("/batches/{batch_id}")
def get_batch(
    batch_id: str,
    user: User = Depends(require_role(Role.BATCH)),
    deps: Any = Depends(get_deps),
) -> BatchView:
    """SEQ-13, SEQ-09: the documents of one batch, with their state and their alerts."""
    documents = [
        BatchDocument(
            slug=book.slug,
            original_filename=book.original_filename,
            state=book.state,
            alerts=list(book.validation.alerts),
        )
        for job in _batch_jobs_or_404(deps, batch_id, user)
        if (book := _book(deps, job.slug)) is not None
    ]
    # Ordonnés par slug, et non dans l'ordre de `list_jobs()` : le port ne spécifie pas
    # cet ordre, et l'adaptateur Firestore ne le garantit pas. La revue groupée afficherait
    # alors ses lignes dans un ordre différent selon l'environnement.
    return BatchView(
        batch_id=batch_id, documents=sorted(documents, key=lambda document: document.slug)
    )


@router.post("/batches/{batch_id}/validate")
def validate_batch(
    batch_id: str,
    body: BatchValidateRequest,
    user: User = Depends(require_role(Role.BATCH)),
    deps: Any = Depends(get_deps),
) -> BatchValidated:
    """SEQ-10: validate several documents of one batch in a single action.

    **Everything is checked before anything is written**, because SEQ-10 asks for a
    validation « en une seule action »: a call that wrote the first two documents and
    then failed on the third would have started sequence B for part of the lot while
    reporting failure, and nothing in the response would say for which ones.

    Both checks go through the same door as the write itself. The batch is read from the
    jobs the caller may see, and each document through `owned_book`, which answers 404
    for somebody else's document (ROLE-13). Reading the document directly here would
    make the answer depend on its state — 404 for a foreign document awaiting
    validation, 400 `INVALID_STATE_TRANSITION` for a foreign document already validated
    — and that difference alone tells a caller the state of a document that is not
    theirs.
    """
    in_batch = {job.slug for job in _visible_jobs(deps, user) if job.batch_id == batch_id}
    for slug in body.slugs:
        if slug not in in_batch:
            raise DocumentNotFoundError(f"document {slug!r} is not part of batch {batch_id!r}")
    for slug in body.slugs:
        book = owned_book(deps, slug, user)
        if book.state is not DocumentState.AWAITING_VALIDATION:
            raise InvalidStateTransitionError(
                f"cannot validate document {slug!r} in state {book.state}"
            )
    for slug in body.slugs:
        validate_document(deps, slug, user, changed=body.changed)
    return BatchValidated(validated=list(body.slugs))
