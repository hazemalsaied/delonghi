"""`GET` and `PUT /books/{slug}/toc` — reading and correcting the table of contents.

SEQ-06: a correction during the review invalidates what was built on top of it, so P7
and P8 run again and the document stays under review. The route does not run them
(ARCH-06): it records the correction and publishes the event that wakes the analysis
worker, which runs exactly the steps the correction marked.

The recording itself lives in `delonghi.core.review_edits`, shared with
`SequenceRunner.revise_toc` which the CLI uses. That sharing is the point: the
correction has to be written to `06_toc/verified.json`, where P7 reads it. A route that
wrote it only on the `Book` would let the re-run rebuild the structure from the *old*
table of contents — SEQ-06 satisfied in status, not in effect.

Correcting is not validating: `POST /books/{slug}/validate` records the human decision
and starts sequence B, while this route leaves the document under review and remembers
the change for that later validation (SEQ-05).
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from pydantic import Field as PydanticField

from delonghi.api.auth import get_deps
from delonghi.api.permissions import require_role
from delonghi.api.routes.books import owned_book, visible_book
from delonghi.api.routes.jobs import latest_job_for
from delonghi.core.errors import JobNotFoundError
from delonghi.core.events import INGESTION_REQUESTED
from delonghi.core.models import Book, TocEntry, User
from delonghi.core.models.enums import NodeKind, NumberingSystem, Role, TocEntryStatus
from delonghi.core.models.provenance import Provenance
from delonghi.core.paths import step_dir
from delonghi.core.ports import Event
from delonghi.core.review_edits import apply_toc_revision

router = APIRouter(tags=["toc"])

TOC_PAGES_DIR = "pages/"
"""Where P4's visual method renders the pages of the table of contents."""


class TocPageImage(BaseModel):
    """A rendered page of the table of contents, handed over as a signed URL."""

    path: str
    signed_url: str


class TocView(BaseModel):
    entries: list[TocEntry]
    page_images: list[TocPageImage]


class TocEntryInput(BaseModel):
    """An entry as a user may edit it (UI-14): title, level, printed page, PDF page.

    Deliberately **not** a `TocEntry`: that model requires a `source`, and a client able
    to send one could pass a hand-typed entry off as an extracted one. The provenance is
    set by the core, and only on the entries that actually changed. `match_score` and
    `matched_text` are P6's own measurements and are not accepted from a client either.
    """

    id: str
    title: str
    level: int = PydanticField(ge=1)
    kind: NodeKind | None = None
    declared_page_raw: str | None = None
    declared_page_system: NumberingSystem = NumberingSystem.NONE
    declared_page_value: int | None = None
    pdf_page: int | None = PydanticField(default=None, ge=1)
    status: TocEntryStatus | None = None


class TocReplacement(BaseModel):
    entries: list[TocEntryInput]


def _toc_page_images(deps: Any, book: Book) -> list[TocPageImage]:
    """Signed URLs of the table-of-contents pages P4 rendered (NFR-20, UI-14).

    Without those images a user cannot check an entry against what is printed. They are
    P4's renders rather than P1's thumbnails: a thumbnail is sized for recognising a
    page, not for reading a line of a table of contents.

    A document whose pages were never rendered — P4 took the textual route — gets an
    empty list rather than an error. The entries are the point of this route.
    """
    prefix = step_dir(book.slug, book.current_version, "P4") + TOC_PAGES_DIR
    try:
        found = sorted(deps.storage.list(prefix))
    except (FileNotFoundError, KeyError):
        return []
    return [TocPageImage(path=path, signed_url=deps.storage.signed_url(path)) for path in found]


@router.get("/books/{slug}/toc")
def get_toc(
    slug: str,
    user: User = Depends(require_role(Role.TESTER)),
    deps: Any = Depends(get_deps),
) -> TocView:
    """§12: the verified table of contents and the URLs of its page images."""
    book = visible_book(deps, slug, user)
    return TocView(entries=list(book.toc), page_images=_toc_page_images(deps, book))


@router.put("/books/{slug}/toc")
def replace_toc(
    slug: str,
    replacement: TocReplacement,
    user: User = Depends(require_role(Role.TESTER)),
    deps: Any = Depends(get_deps),
) -> Book:
    """SEQ-06, SEQ-05, SEQ-03: record a corrected table of contents and plan P7 and P8."""
    book = owned_book(deps, slug, user)
    job = latest_job_for(deps, slug)
    if job is None:
        raise JobNotFoundError(f"no job for document {slug!r}")

    entries = [
        TocEntry(**entry.model_dump(), source=Provenance.MANUAL) for entry in replacement.entries
    ]
    now = deps.clock.now()
    edit = apply_toc_revision(deps.state_store, deps.storage, job, book, entries, now)
    deps.event_publisher.publish(
        Event(
            event=INGESTION_REQUESTED,
            slug=slug,
            version=job.version,
            timestamp=now,
            payload={"job_id": job.id, "reason": "toc", "steps": list(edit.rerun)},
        )
    )
    return edit.book
