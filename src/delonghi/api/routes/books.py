"""`GET /books`, `GET /books/{slug}` (ROLE-13, NFR-30, NFR-31): own and visible-demo documents.

`visible_book` and `owned_book` are the two access rules the other document routes
share: reading follows ROLE-13's visibility, writing is restricted to the owner and
the `admin` (SEQ-04). Both raise `DocumentNotFoundError` rather than a 403, so a
private document's existence is never revealed.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends

from delonghi.api.auth import get_deps
from delonghi.api.permissions import require_role
from delonghi.core.errors import DocumentNotFoundError
from delonghi.core.models import Book, User
from delonghi.core.models.enums import Role
from delonghi.core.visibility import is_public_demo

router = APIRouter(tags=["books"])


def _is_visible(book: Book, user: User) -> bool:
    """Le propriétaire et l'`admin` lisent tout ; les autres, les démos publiques.

    La seconde moitié est la règle de NFR-30, partagée avec les routes publiques et avec
    l'export de la démonstration : `core.visibility.is_public_demo`.
    """
    if user.role is Role.ADMIN or book.owner_id == user.id:
        return True
    return is_public_demo(book)


def visible_book(deps: Any, slug: str, user: User) -> Book:
    """The document, if the caller may read it (ROLE-13, NFR-30, NFR-31)."""
    book = deps.state_store.get_book(slug)
    if book is None or not _is_visible(book, user):
        raise DocumentNotFoundError(f"no document {slug!r}")
    return book


def owned_book(deps: Any, slug: str, user: User) -> Book:
    """The document, if the caller owns it or is an `admin` (SEQ-04): for writes."""
    book = deps.state_store.get_book(slug)
    if book is None or not (book.owner_id == user.id or user.role is Role.ADMIN):
        raise DocumentNotFoundError(f"no document {slug!r}")
    return book


@router.get("/books")
def list_books(
    user: User = Depends(require_role(Role.TESTER)), deps: Any = Depends(get_deps)
) -> list[Book]:
    books = deps.state_store.list_books()
    return sorted((b for b in books if _is_visible(b, user)), key=lambda b: b.slug)


@router.get("/books/{slug}")
def get_book(
    slug: str, user: User = Depends(require_role(Role.TESTER)), deps: Any = Depends(get_deps)
) -> Book:
    return visible_book(deps, slug, user)
