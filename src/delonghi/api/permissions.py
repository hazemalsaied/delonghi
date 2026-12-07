"""Role checks against the §3.2 permission matrix (API-03, ROLE-10)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from fastapi import Depends

from delonghi.api.auth import Identity, get_deps, get_identity
from delonghi.api.errors import APIError
from delonghi.core.models import User
from delonghi.core.models.enums import Role

_ROLE_RANK: dict[Role, int] = {role: rank for rank, role in enumerate(Role)}


def _get_or_create_user(deps: Any, identity: Identity) -> User:
    user = deps.state_store.get_user(identity.uid)
    if user is not None:
        return user
    user = User(
        id=identity.uid,
        email=identity.email or "",
        display_name=identity.email or identity.uid,
        role=Role.TESTER,
        created_at=deps.clock.now(),
    )
    deps.state_store.save_user(user)
    return user


def require_role(minimum: Role) -> Callable[..., User]:
    """FastAPI dependency: resolve (or create, ROLE-02) the caller, enforce `minimum`."""

    def _dependency(
        identity: Identity = Depends(get_identity), deps: Any = Depends(get_deps)
    ) -> User:
        user = _get_or_create_user(deps, identity)
        if _ROLE_RANK[user.role] < _ROLE_RANK[minimum]:
            raise APIError(403, "FORBIDDEN", f"role {user.role.value!r} cannot perform this action")
        return user

    return _dependency
