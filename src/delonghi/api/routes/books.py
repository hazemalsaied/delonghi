"""`GET /books`, `GET /books/{slug}` (ROLE-13, NFR-30, NFR-31): own and visible-demo documents."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends

from delonghi.api.auth import get_deps
from delonghi.api.permissions import require_role
from delonghi.core.errors import DocumentNotFoundError
from delonghi.core.models import Book, User
from delonghi.core.models.enums import RightsLevel, Role

router = APIRouter(tags=["books"])

_VISIBLE_DEMO_RIGHTS = {RightsLevel.PUBLIC_DOMAIN, RightsLevel.LICENSED}


def _is_visible(book: Book, user: User) -> bool:
    if user.role is Role.ADMIN or book.owner_id == user.id:
        return True
    return book.is_demo and book.rights_level in _VISIBLE_DEMO_RIGHTS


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
    book = deps.state_store.get_book(slug)
    if book is None or not _is_visible(book, user):
        raise DocumentNotFoundError(f"no document {slug!r}")
    return book
