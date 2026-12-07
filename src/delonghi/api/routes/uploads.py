"""`POST /uploads` (API-02, API-03): a signed URL to upload a source PDF.

The upload path lives under `uploads/`, distinct from `runs/` (NAM-10): it is
not yet attached to a document slug, which only exists from P0 onward.
"""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from delonghi.api.auth import get_deps
from delonghi.api.permissions import require_role
from delonghi.core.models import User
from delonghi.core.models.enums import Role

router = APIRouter(tags=["uploads"])


class UploadRequest(BaseModel):
    filename: str


class UploadResponse(BaseModel):
    upload_uri: str
    signed_url: str


@router.post("/uploads")
def create_upload_url(
    body: UploadRequest,
    user: User = Depends(require_role(Role.TESTER)),
    deps: Any = Depends(get_deps),
) -> UploadResponse:
    upload_uri = f"uploads/{uuid.uuid4().hex}.pdf"
    signed_url = deps.storage.signed_url(upload_uri, method="PUT")
    return UploadResponse(upload_uri=upload_uri, signed_url=signed_url)
