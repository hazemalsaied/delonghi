"""`POST /books/{slug}/cover` — cover rectifications (P2-04, P2-05, P2-07).

The route **validates and plans**; the worker applies. `delonghi.core.cover_ops` does
the real work, but it imports the container and P2's step code, which ARCH-06 keeps out
of the request cycle — and rendering a page or fetching a cover by ISBN is not work for
an HTTP handler anyway.

Validation is not a formality here. A rectification accepted without its parameters
would be a request nothing could carry out: the step would be planned, a worker would
run P2's default behaviour, and the user's choice would vanish. So the parameters are
checked up front and stored on the step (`JobStep.request`, SCH-10), and an invalid
rectification plans nothing at all.
"""

from __future__ import annotations

from typing import Any, cast

from fastapi import APIRouter, Depends
from pydantic import BaseModel, JsonValue

from delonghi.api.auth import get_deps
from delonghi.api.permissions import require_role
from delonghi.api.routes.books import owned_book
from delonghi.api.routes.jobs import latest_job_for
from delonghi.core.errors import InvalidRectificationError, JobNotFoundError
from delonghi.core.events import INGESTION_REQUESTED
from delonghi.core.isbn import as_isbn
from delonghi.core.models import Book, CoverOperation, CoverRectification, JobStep, User
from delonghi.core.models.enums import Role, StepStatus
from delonghi.core.paths import document_dir, upload_dir
from delonghi.core.ports import Event

router = APIRouter(tags=["cover"])

COVER_STEP = "P2"


class CoverPlanned(BaseModel):
    """What the client gets back: where to look for the result, not the result."""

    job_id: str
    step: str
    scheduled_for: str


def _validate(rectification: CoverRectification, book: Book, user: User) -> None:
    """P2-04: refuse a rectification the worker could not carry out.

    Deliberately the same checks as `cover_ops.rectify`, which stays the authority:
    this one spares the user a job that would fail minutes later, it does not replace
    the other.
    """
    match rectification.operation:
        case CoverOperation.SELECT_PAGE:
            if rectification.page is None:
                raise InvalidRectificationError("select_page needs a page")
        case CoverOperation.CROP:
            box = rectification.crop
            if box is None:
                raise InvalidRectificationError("crop needs a crop box")
            if not (box.left < box.right and box.top < box.bottom):
                raise InvalidRectificationError("crop box is empty or inverted")
        case CoverOperation.UPLOAD:
            if not rectification.upload_uri:
                raise InvalidRectificationError("upload needs an uploaded image")
            # Either an image already filed under the document, or the caller's own
            # upload (`uploads/{user_id}/`, NAM-10). Demanding `runs/{slug}/` alone made
            # the rectification unreachable: `POST /uploads` is the only route that hands
            # out a signed URL to write with, and it writes under `uploads/`. This is the
            # authorization boundary — the owner is read from the token, never from the
            # body — so `cover_ops` can then trust the path it was given.
            allowed = (document_dir(book.slug), upload_dir(user.id))
            if not rectification.upload_uri.startswith(allowed):
                raise InvalidRectificationError(
                    "the uploaded image must belong to this document or to your own uploads"
                )
        case CoverOperation.ISBN:
            if not rectification.isbn:
                raise InvalidRectificationError("isbn needs an ISBN")
            # Through `isbn.as_isbn`, shared with `cover_ops`, and not against the raw
            # string: an ISBN is printed with hyphens, which is the form a person copies
            # from the back of a book. Matching the pattern on the raw string refused
            # almost every real ISBN while the worker would have accepted it.
            if as_isbn(rectification.isbn) is None:
                raise InvalidRectificationError(f"not an ISBN: {rectification.isbn!r}")

    # A page beyond the document would render nothing. `page_count` is set by P0, so an
    # unknown count means we cannot tell — and refusing then would block a legitimate
    # rectification on a document whose ingestion is still in progress.
    page = rectification.page
    if page is not None and book.page_count is not None and page > book.page_count:
        raise InvalidRectificationError(
            f"page {page} is beyond the document ({book.page_count} pages)"
        )


@router.post("/books/{slug}/cover", status_code=202)
def rectify_cover(
    slug: str,
    rectification: CoverRectification,
    user: User = Depends(require_role(Role.TESTER)),
    deps: Any = Depends(get_deps),
) -> CoverPlanned:
    """P2-04, P2-05, P2-07, SCH-10: plan a rectification with its parameters.

    Works the same for a document that came from a batch as for a one-shot one
    (P2-07): the rectification targets a document, never a job mode.
    """
    book = owned_book(deps, slug, user)
    _validate(rectification, book, user)

    job = latest_job_for(deps, slug)
    if job is None:
        raise JobNotFoundError(f"no job for document {slug!r}")

    now = deps.clock.now()
    request = cast("dict[str, JsonValue]", rectification.model_dump(mode="json"))
    # `scheduled` with its parameters: that is how the worker finds both the work and
    # what was asked for (SCH-10). A step planned without its `request` would be run
    # with P2's default behaviour, and the person's choice would simply vanish.
    deps.state_store.save_job(
        job.model_copy(
            update={
                "steps": [
                    JobStep(
                        step=entry.step,
                        status=StepStatus.SCHEDULED,
                        scheduled_for=now,
                        request=request,
                    )
                    if entry.step == COVER_STEP
                    else entry
                    for entry in job.steps
                ]
            }
        )
    )
    deps.event_publisher.publish(
        Event(
            event=INGESTION_REQUESTED,
            slug=slug,
            version=job.version,
            timestamp=now,
            payload={"job_id": job.id, "reason": "cover", "steps": [COVER_STEP]},
        )
    )
    return CoverPlanned(job_id=job.id, step=COVER_STEP, scheduled_for=now.isoformat())
