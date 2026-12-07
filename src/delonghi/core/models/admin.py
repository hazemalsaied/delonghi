"""Admin-editable defaults (DATA-13)."""

from __future__ import annotations

from pydantic import AwareDatetime, JsonValue
from pydantic import Field as PydanticField

from delonghi.core.models.base import PersistedModel

ADMIN_DEFAULTS_ID = "default"
"""DATA-13: `AdminDefaults` is a singleton, always stored under this id."""


class AdminDefaults(PersistedModel):
    """The default configuration an `admin` may edit (DATA-13).

    `config` is a *fragment* of `PipelineConfig`, not a whole one: it carries only
    the keys the admin overrode, and merges above the reference configuration and
    below the preset and the request (DATA-13). Presets stay file-defined (CFG-05).
    """

    id: str = ADMIN_DEFAULTS_ID
    config: dict[str, JsonValue] = PydanticField(default_factory=dict)
    updated_by: str | None = None
    updated_at: AwareDatetime | None = None
