"""`POST /batches`, `POST /batches/{id}/validate` (ROLE-04, SEQ-10, ARCH-40)."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, JsonValue

from delonghi.api.auth import get_deps
from delonghi.api.permissions import require_role
from delonghi.api.routes.jobs import create_job
from delonghi.api.routes.review import validate_document
from delonghi.core.errors import DocumentNotFoundError
from delonghi.core.models import JobMode, LlmSchedule, ReviewGate, User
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


@router.post("/batches/{batch_id}/validate")
def validate_batch(
    batch_id: str,
    body: BatchValidateRequest,
    user: User = Depends(require_role(Role.BATCH)),
    deps: Any = Depends(get_deps),
) -> BatchValidated:
    """SEQ-10: validate several documents of one batch in a single action.

    Every slug is checked against the batch before anything is written, so a slug
    from outside the batch leaves the whole call without effect.
    """
    in_batch = {job.slug for job in deps.state_store.list_jobs() if job.batch_id == batch_id}
    for slug in body.slugs:
        if slug not in in_batch:
            raise DocumentNotFoundError(f"document {slug!r} is not part of batch {batch_id!r}")
    for slug in body.slugs:
        validate_document(deps, slug, user, changed=body.changed)
    return BatchValidated(validated=list(body.slugs))
