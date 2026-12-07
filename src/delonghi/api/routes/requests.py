"""`/requests`: a tester's ingestion requests, approved or rejected by an admin (ROLE-02, NFR-32)."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, JsonValue

from delonghi.api.auth import get_deps
from delonghi.api.errors import APIError
from delonghi.api.permissions import require_role
from delonghi.api.routes.jobs import create_job
from delonghi.api.routes.uploads import upload_basename
from delonghi.core.models import (
    IngestionRequest,
    JobMode,
    LlmSchedule,
    RequestStatus,
    ReviewGate,
    RightsDeclaration,
    User,
)
from delonghi.core.models.enums import Role

router = APIRouter(tags=["requests"])


class DeclarationBody(BaseModel):
    """NFR-32: the client states the text; the server stamps the time."""

    text: str


class RequestBody(BaseModel):
    upload_uri: str
    rights_declaration: DeclarationBody


class ApproveBody(BaseModel):
    config: dict[str, JsonValue] = {}
    preset: str | None = None
    llm_schedule: LlmSchedule | None = None
    review_gate: ReviewGate | None = None


class RejectBody(BaseModel):
    reason: str


def _request_or_404(deps: Any, request_id: str) -> IngestionRequest:
    request = deps.state_store.get_request(request_id)
    if request is None:
        raise APIError(404, "REQUEST_NOT_FOUND", f"no request {request_id!r}")
    return request


@router.post("/requests", status_code=201)
def submit_request(
    body: RequestBody,
    user: User = Depends(require_role(Role.TESTER)),
    deps: Any = Depends(get_deps),
) -> IngestionRequest:
    """NFR-32: the rights declaration is timestamped by the server, never by the client."""
    request = IngestionRequest(
        id=uuid.uuid4().hex,
        user_id=user.id,
        upload_uri=body.upload_uri,
        rights_declaration=RightsDeclaration(
            text=body.rights_declaration.text, declared_at=deps.clock.now()
        ),
        status=RequestStatus.PENDING,
    )
    deps.state_store.save_request(request)
    return request


@router.get("/requests")
def list_requests(
    user: User = Depends(require_role(Role.TESTER)), deps: Any = Depends(get_deps)
) -> list[IngestionRequest]:
    """ROLE-13: a tester sees only their own requests; an `admin` sees them all."""
    if user.role is Role.ADMIN:
        requests: list[IngestionRequest] = deps.state_store.list_requests()
        return requests
    return list(deps.state_store.list_requests(user_id=user.id))


@router.post("/requests/{request_id}/approve")
def approve_request(
    request_id: str,
    body: ApproveBody,
    _: User = Depends(require_role(Role.ADMIN)),
    deps: Any = Depends(get_deps),
) -> IngestionRequest:
    """ROLE-05: approving creates the document and its job for the requester (ARCH-40)."""
    request = _request_or_404(deps, request_id)
    job = create_job(
        deps,
        owner_id=request.user_id,
        upload_uri=request.upload_uri,
        # NAM-06: `POST /uploads` keeps the original name as the last path segment,
        # since `IngestionRequest` (§14.2) has no field of its own for it.
        original_filename=upload_basename(request.upload_uri),
        mode=JobMode.ONESHOT,
        preset=body.preset,
        override=body.config,
        llm_schedule=body.llm_schedule,
        review_gate=body.review_gate,
    )
    approved = request.model_copy(
        update={"status": RequestStatus.APPROVED, "job_id": job.id, "config": body.config}
    )
    deps.state_store.save_request(approved)
    return approved


@router.post("/requests/{request_id}/reject")
def reject_request(
    request_id: str,
    body: RejectBody,
    _: User = Depends(require_role(Role.ADMIN)),
    deps: Any = Depends(get_deps),
) -> IngestionRequest:
    request = _request_or_404(deps, request_id)
    rejected = request.model_copy(
        update={"status": RequestStatus.REJECTED, "admin_comment": body.reason}
    )
    deps.state_store.save_request(rejected)
    return rejected
