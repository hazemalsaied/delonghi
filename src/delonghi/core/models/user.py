"""Users and quotas."""

from __future__ import annotations

from pydantic import AwareDatetime
from pydantic import Field as PydanticField

from delonghi.core.models.base import CoreModel, PersistedModel
from delonghi.core.models.enums import Role


class Quotas(CoreModel):
    """Per-user quotas (ROLE-14). `None` means no limit."""

    pending_requests: int | None = PydanticField(default=None, ge=0)
    pages_per_month: int | None = PydanticField(default=None, ge=0)
    cost_per_month_usd: float | None = PydanticField(default=None, ge=0.0)


class User(PersistedModel):
    id: str
    email: str
    display_name: str
    role: Role = Role.TESTER
    quotas: Quotas = PydanticField(default_factory=Quotas)
    created_at: AwareDatetime
    disabled: bool = False
