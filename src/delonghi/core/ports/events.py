"""`EventPublisher` port (ARCH-28) and the event envelope (EVT-01)."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from pydantic import AwareDatetime, JsonValue
from pydantic import Field as PydanticField

from delonghi.core.models.base import NonEmptyStr, PersistedModel, Slug


class Event(PersistedModel):
    """JSON envelope: `event`, `schema_version`, `slug`, `version`, `timestamp`, `payload`."""

    event: NonEmptyStr
    slug: Slug
    version: int = PydanticField(ge=1)
    timestamp: AwareDatetime
    payload: dict[str, JsonValue] = PydanticField(default_factory=dict)


@runtime_checkable
class EventPublisher(Protocol):
    def publish(self, event: Event) -> None: ...
