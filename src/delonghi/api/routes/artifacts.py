"""`GET /books/{slug}/artifacts`: the document's artifacts with time-limited URLs (NFR-20)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from delonghi.api.auth import get_deps
from delonghi.api.permissions import require_role
from delonghi.api.routes.books import visible_book
from delonghi.core.models import User
from delonghi.core.models.enums import Role
from delonghi.core.paths import document_dir

router = APIRouter(tags=["artifacts"])


class ArtifactLink(BaseModel):
    path: str
    signed_url: str


@router.get("/books/{slug}/artifacts")
def list_artifacts(
    slug: str,
    user: User = Depends(require_role(Role.TESTER)),
    deps: Any = Depends(get_deps),
) -> list[ArtifactLink]:
    """NFR-20: every artifact is handed over as a signed URL, never as raw bytes.

    `signed_url` is specific to the Cloud Storage adapter, not part of the `Storage`
    port (a local file system has no URL to sign).
    """
    book = visible_book(deps, slug, user)
    paths = sorted(deps.storage.list(document_dir(book.slug)))
    return [ArtifactLink(path=path, signed_url=deps.storage.signed_url(path)) for path in paths]
