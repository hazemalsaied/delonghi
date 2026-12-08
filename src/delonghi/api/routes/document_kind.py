"""`PATCH /books/{slug}/document-kind` — `book` or `article` during the review (P3-10).

Changing what a document *is* invalidates part of its analysis: `article` → `book`
re-runs P4 to P8, and `book` → `article` skips P4 and P6 — an article has no table of
contents to draft or verify — and re-runs P7 and P8. The two directions are two rules,
not a rule and its inverse.

The route records the change and marks the steps; the analysis worker runs them
(ARCH-06). Both halves come from `delonghi.core.review_edits`, shared with
`SequenceRunner.change_document_kind` which the CLI uses, so the rule exists once.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from delonghi.api.auth import get_deps
from delonghi.api.permissions import require_role
from delonghi.api.routes.books import owned_book
from delonghi.api.routes.jobs import latest_job_for
from delonghi.core.errors import JobNotFoundError
from delonghi.core.events import INGESTION_REQUESTED
from delonghi.core.models import Book, User
from delonghi.core.models.enums import DocumentKind, Role
from delonghi.core.ports import Event
from delonghi.core.review_edits import apply_document_kind

router = APIRouter(tags=["document-kind"])


class DocumentKindPatch(BaseModel):
    document_kind: DocumentKind


@router.patch("/books/{slug}/document-kind")
def patch_document_kind(
    slug: str,
    patch: DocumentKindPatch,
    user: User = Depends(require_role(Role.TESTER)),
    deps: Any = Depends(get_deps),
) -> Book:
    """P3-10, SEQ-05: change the document kind during the review and plan the reruns."""
    book = owned_book(deps, slug, user)
    job = latest_job_for(deps, slug)
    if job is None:
        raise JobNotFoundError(f"no job for document {slug!r}")

    now = deps.clock.now()
    edit = apply_document_kind(deps.state_store, job, book, patch.document_kind, now)
    if edit.rerun:
        deps.event_publisher.publish(
            Event(
                event=INGESTION_REQUESTED,
                slug=slug,
                version=job.version,
                timestamp=now,
                payload={"job_id": job.id, "reason": "document_kind", "steps": list(edit.rerun)},
            )
        )
    return edit.book
