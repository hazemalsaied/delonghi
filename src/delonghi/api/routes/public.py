"""Public, unauthenticated routes (ROLE-01, ROLE-12): demo documents only (NFR-30)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends

from delonghi.api.auth import get_deps
from delonghi.core.errors import DocumentNotFoundError
from delonghi.core.models import Book
from delonghi.core.visibility import is_public_demo

router = APIRouter(prefix="/public", tags=["public"])

_is_public_demo = is_public_demo
"""NFR-30, one rule in one place: `core.visibility`. The export of the static demo
(UI-03) applies the same function, so what the demo publishes and what this route
serves cannot diverge."""


@router.get("/books")
def list_public_books(deps: Any = Depends(get_deps)) -> list[Book]:
    return sorted(
        (b for b in deps.state_store.list_books() if _is_public_demo(b)), key=lambda b: b.slug
    )


@router.get("/books/{slug}")
def get_public_book(slug: str, deps: Any = Depends(get_deps)) -> Book:
    book = deps.state_store.get_book(slug)
    if book is None or not _is_public_demo(book):
        raise DocumentNotFoundError(f"no public document {slug!r}")
    return book
