"""`POST /uploads` (API-02, API-03): a signed URL to upload a source PDF.

The upload path lives under `uploads/{user_id}/`, distinct from `runs/` (NAM-10): it
is not yet attached to a document slug, which only exists from P0 onward. The original
file name is kept as the last segment of the path, because NAM-06 requires it verbatim
and `IngestionRequest` (§14.2) has no field for it: an approved request recovers it
from the URI.

The owner is a segment of the path, not a detail: a cover rectification accepts an
uploaded image (P2-04) and must be able to tell the caller's own upload from anybody
else's. Without the owner in the path, the only options were to refuse every upload —
which is what happened — or to accept the whole upload area.
"""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from delonghi.api.auth import get_deps
from delonghi.api.errors import APIError
from delonghi.api.permissions import require_role
from delonghi.core.models import User
from delonghi.core.models.enums import Role
from delonghi.core.paths import upload_dir

router = APIRouter(tags=["uploads"])


class UploadRequest(BaseModel):
    filename: str


class UploadResponse(BaseModel):
    upload_uri: str
    signed_url: str


def upload_basename(upload_uri: str) -> str:
    """The original file name kept by `upload_uri` (NAM-06)."""
    return upload_uri.replace("\\", "/").rsplit("/", 1)[-1]


def _safe_basename(filename: str) -> str:
    """The file name without any directory part; rejects what is not a logical segment."""
    name = filename.replace("\\", "/").rsplit("/", 1)[-1].strip()
    if not name or name in {".", ".."}:
        raise APIError(422, "VALIDATION_ERROR", f"not a usable file name: {filename!r}")
    return name


@router.post("/uploads")
def create_upload_url(
    body: UploadRequest,
    user: User = Depends(require_role(Role.TESTER)),
    deps: Any = Depends(get_deps),
) -> UploadResponse:
    upload_uri = f"{upload_dir(user.id)}{uuid.uuid4().hex}/{_safe_basename(body.filename)}"
    signed_url = deps.storage.signed_url(upload_uri, method="PUT")
    return UploadResponse(upload_uri=upload_uri, signed_url=signed_url)
