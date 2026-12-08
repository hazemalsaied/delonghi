"""`POST /admin/books/{slug}/demo` — mark a document as a demonstration (admin).

ROLE-01 and ROLE-13 let a `viewer` see demonstration documents, and `visible_book`
only exposes those whose rights are `public_domain` or `licensed`. Marking a
`copyrighted` document would therefore create a demonstration document nobody can
open — refused here rather than left as an inconsistent state somebody has to debug
later.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from delonghi.api.auth import get_deps
from delonghi.api.permissions import require_role
from delonghi.core.errors import DocumentNotFoundError, InvalidDemoDocumentError
from delonghi.core.models import Book, User
from delonghi.core.models.enums import RightsLevel, Role

router = APIRouter(tags=["admin"])

DEMO_RIGHTS = frozenset({RightsLevel.PUBLIC_DOMAIN, RightsLevel.LICENSED})
"""The rights levels a `viewer` may see (ROLE-01, and `books.visible_book`)."""


class DemoFlag(BaseModel):
    is_demo: bool = True


@router.post("/admin/books/{slug}/demo")
def mark_as_demo(
    slug: str,
    flag: DemoFlag,
    user: User = Depends(require_role(Role.ADMIN)),
    deps: Any = Depends(get_deps),
) -> Book:
    """ROLE-01, ROLE-13: mark or unmark a document as a demonstration document.

    An `admin` sees every document, so the lookup is direct; a slug that does not exist
    is a 404 like anywhere else.
    """
    book = deps.state_store.get_book(slug)
    if book is None:
        raise DocumentNotFoundError(f"no document {slug!r}")
    if flag.is_demo and book.rights_level not in DEMO_RIGHTS:
        raise InvalidDemoDocumentError(
            f"a {book.rights_level.value} document would stay invisible to a viewer; "
            "change its rights level first"
        )

    book = book.model_copy(update={"is_demo": flag.is_demo})
    deps.state_store.save_book(book)
    return book
