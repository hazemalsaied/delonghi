"""`GET /books/{slug}/usage`: the document's aggregated usage ledger (USE-05)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends

from delonghi.api.auth import get_deps
from delonghi.api.permissions import require_role
from delonghi.api.routes.books import visible_book
from delonghi.core.models import UsageSummary, User
from delonghi.core.models.enums import Role

router = APIRouter(tags=["usage"])


@router.get("/books/{slug}/usage")
def get_usage(
    slug: str,
    user: User = Depends(require_role(Role.TESTER)),
    deps: Any = Depends(get_deps),
) -> UsageSummary:
    """USE-05: the per-step and per-model totals already aggregated on the document."""
    return visible_book(deps, slug, user).usage_summary
