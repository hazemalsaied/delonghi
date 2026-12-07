"""`GET /admin/users`, `PATCH /admin/users/{id}` (ROLE-05): user, role and quota management."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from delonghi.api.auth import get_deps
from delonghi.api.errors import APIError
from delonghi.api.permissions import require_role
from delonghi.core.models import Quotas, User
from delonghi.core.models.enums import Role

router = APIRouter(prefix="/admin", tags=["admin"])


class UserUpdate(BaseModel):
    role: Role | None = None
    quotas: Quotas | None = None
    disabled: bool | None = None


@router.get("/users")
def list_users(
    _: User = Depends(require_role(Role.ADMIN)), deps: Any = Depends(get_deps)
) -> list[User]:
    return sorted(deps.state_store.list_users(), key=lambda u: u.id)


@router.patch("/users/{user_id}")
def update_user(
    user_id: str,
    body: UserUpdate,
    _: User = Depends(require_role(Role.ADMIN)),
    deps: Any = Depends(get_deps),
) -> User:
    target = deps.state_store.get_user(user_id)
    if target is None:
        raise APIError(404, "USER_NOT_FOUND", f"no user {user_id!r}")
    updates = body.model_dump(exclude_unset=True)
    updated = target.model_copy(update=updates)
    deps.state_store.save_user(updated)
    return updated
