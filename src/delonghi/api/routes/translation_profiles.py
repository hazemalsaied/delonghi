"""`/translation-profiles`: a user's own profiles, plus the shared ones (P11-04, ROLE-05).

A profile is visible to its owner, to an `admin`, and to everyone when `shared`.
Only an `admin` may create, modify or share a `shared` profile (ROLE-05).
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from delonghi.api.auth import get_deps
from delonghi.api.errors import APIError
from delonghi.api.permissions import require_role
from delonghi.core.models import GlossaryEntry, TranslationProfile, User
from delonghi.core.models.enums import Role

router = APIRouter(prefix="/translation-profiles", tags=["translation-profiles"])


class ProfileCreate(BaseModel):
    id: str
    name: str
    model: str
    shared: bool = False
    instructions: str = ""
    glossary: list[GlossaryEntry] = []
    owner: str | None = None
    """Ignored: the owner is always the caller."""


class ProfileUpdate(BaseModel):
    name: str | None = None
    model: str | None = None
    shared: bool | None = None
    instructions: str | None = None
    glossary: list[GlossaryEntry] | None = None


class ProfileDeleted(BaseModel):
    deleted: str


def _visible(profile: TranslationProfile, user: User) -> bool:
    return profile.shared or profile.owner == user.id or user.role is Role.ADMIN


def _readable_or_404(deps: Any, profile_id: str, user: User) -> TranslationProfile:
    profile = deps.state_store.get_translation_profile(profile_id)
    if profile is None or not _visible(profile, user):
        raise APIError(404, "TRANSLATION_PROFILE_NOT_FOUND", f"no profile {profile_id!r}")
    return profile


def _writable_or_error(deps: Any, profile_id: str, user: User) -> TranslationProfile:
    """Readable, plus: a `shared` profile is only an `admin`'s to change (ROLE-05)."""
    profile = deps.state_store.get_translation_profile(profile_id)
    is_admin = user.role is Role.ADMIN
    if profile is None or not (profile.owner == user.id or is_admin or profile.shared):
        raise APIError(404, "TRANSLATION_PROFILE_NOT_FOUND", f"no profile {profile_id!r}")
    if profile.shared and not is_admin:
        raise APIError(403, "FORBIDDEN", "only an admin manages shared translation profiles")
    return profile


@router.get("")
def list_profiles(
    user: User = Depends(require_role(Role.ONESHOT)), deps: Any = Depends(get_deps)
) -> list[TranslationProfile]:
    profiles = deps.state_store.list_translation_profiles()
    return [p for p in profiles if p.shared or p.owner == user.id]


@router.post("", status_code=201)
def create_profile(
    body: ProfileCreate,
    user: User = Depends(require_role(Role.ONESHOT)),
    deps: Any = Depends(get_deps),
) -> TranslationProfile:
    if body.shared and user.role is not Role.ADMIN:
        raise APIError(403, "FORBIDDEN", "only an admin creates a shared translation profile")
    profile = TranslationProfile(
        id=body.id,
        name=body.name,
        owner=user.id,
        shared=body.shared,
        instructions=body.instructions,
        glossary=body.glossary,
        model=body.model,
    )
    deps.state_store.save_translation_profile(profile)
    return profile


@router.get("/{profile_id}")
def get_profile(
    profile_id: str,
    user: User = Depends(require_role(Role.ONESHOT)),
    deps: Any = Depends(get_deps),
) -> TranslationProfile:
    return _readable_or_404(deps, profile_id, user)


@router.patch("/{profile_id}")
def update_profile(
    profile_id: str,
    body: ProfileUpdate,
    user: User = Depends(require_role(Role.ONESHOT)),
    deps: Any = Depends(get_deps),
) -> TranslationProfile:
    profile = _writable_or_error(deps, profile_id, user)
    updates = body.model_dump(exclude_unset=True, exclude_none=True)
    if updates.get("shared") and user.role is not Role.ADMIN:
        raise APIError(403, "FORBIDDEN", "only an admin shares a translation profile")
    updated = profile.model_copy(update=updates)
    deps.state_store.save_translation_profile(updated)
    return updated


@router.delete("/{profile_id}")
def delete_profile(
    profile_id: str,
    user: User = Depends(require_role(Role.ONESHOT)),
    deps: Any = Depends(get_deps),
) -> ProfileDeleted:
    profile = _writable_or_error(deps, profile_id, user)
    deps.state_store.delete_translation_profile(profile.id)
    return ProfileDeleted(deleted=profile.id)
