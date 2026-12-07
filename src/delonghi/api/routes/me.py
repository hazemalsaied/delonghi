"""`GET /me` (ROLE-02): the caller's own profile, role and quotas."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from delonghi.api.permissions import require_role
from delonghi.core.models import User
from delonghi.core.models.enums import Role

router = APIRouter(tags=["me"])


@router.get("/me")
def get_me(user: User = Depends(require_role(Role.TESTER))) -> User:
    return user
