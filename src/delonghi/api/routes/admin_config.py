"""`GET`/`PUT /admin/config`: the admin-editable default configuration (DATA-13, CFG-05).

The written fragment is validated by merging it over the reference configuration
and validating the result as a `PipelineConfig` (CFG-01), which also rejects a
fragment carrying a secret (CFG-06). An invalid fragment answers 400
`INVALID_CONFIG`; nothing is persisted. Presets stay files (CFG-05): this route
only lists and applies them, and a body that tries to redefine them is refused.

`resolve_config` is DATA-13's merge order, shared with job creation:
reference < `AdminDefaults` < preset < request.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, JsonValue, ValidationError

from delonghi.api.auth import get_deps
from delonghi.api.errors import APIError
from delonghi.api.permissions import require_role
from delonghi.core.config import PipelineConfig, load_config, read_yaml_layer
from delonghi.core.errors import ConfigError
from delonghi.core.models import AdminDefaults, User
from delonghi.core.models.enums import Role

router = APIRouter(prefix="/admin", tags=["admin"])

REPOSITORY_PRESETS = Path(__file__).resolve().parents[4] / "config" / "presets"
"""CFG-05: presets are files shipped with the image, never editable state.

This default assumes the repository layout. A deployment that installs the
package elsewhere must point `ApiDeps.presets_dir` at the directory where
`config/presets/` was copied (a T-044 packaging dependency): a missing directory
raises rather than silently reporting that no preset exists.
"""


class ConfigBody(BaseModel):
    """`extra="forbid"`: a body that also tries to set `presets` is refused (CFG-05)."""

    model_config = ConfigDict(extra="forbid")

    config: dict[str, JsonValue]


class ConfigView(BaseModel):
    config: dict[str, JsonValue]
    presets: list[str]
    defaults: dict[str, JsonValue]
    """The stored `AdminDefaults` fragment, `{}` when there is none (DATA-13).

    Distinct from `config`, which is the **resolved** configuration: the fragment is
    only what an admin chose to override. Both are needed, and for different reasons —
    without the fragment the administration form cannot reopen on what was saved, and
    since `PUT` replaces the fragment, every default not retyped would be erased at the
    first save. Prefilling with the resolved configuration instead would be worse: it
    would freeze the whole reference as an admin default and make presets inoperative,
    presets merging *above* `AdminDefaults`.
    """


def presets_dir(deps: Any) -> Path:
    """Where the presets live, failing loudly rather than reporting that none exist.

    A missing directory is a packaging mistake on the server's side, not a bad
    request, hence 500: answering 200 with an empty list would contradict CFG-05
    silently.
    """
    directory: Path = getattr(deps, "presets_dir", None) or REPOSITORY_PRESETS
    if not directory.is_dir():
        raise APIError(500, "PRESETS_UNAVAILABLE", f"no preset directory at {directory} (CFG-05)")
    return directory


def preset_names(deps: Any) -> list[str]:
    return sorted(path.stem for path in presets_dir(deps).glob("*.yaml"))


def preset_layer(deps: Any, name: str | None) -> dict[str, JsonValue]:
    if name is None:
        return {}
    path = presets_dir(deps) / f"{name}.yaml"
    if not path.is_file():
        raise ConfigError(f"unknown preset {name!r} (CFG-05)")
    layer: dict[str, JsonValue] = read_yaml_layer(path)
    return layer


def admin_fragment(deps: Any) -> dict[str, JsonValue]:
    defaults: AdminDefaults | None = deps.state_store.get_admin_defaults()
    return defaults.config if defaults is not None else {}


def resolve_config(
    deps: Any,
    *,
    preset: str | None = None,
    override: dict[str, JsonValue] | None = None,
) -> PipelineConfig:
    """DATA-13: reference < `AdminDefaults` < preset < request, validated as a whole."""
    try:
        return load_config(admin_fragment(deps), preset_layer(deps, preset), override or {})
    except ValidationError as exc:
        raise ConfigError(f"invalid configuration: {exc}") from exc


def _view(deps: Any) -> ConfigView:
    """The resolved configuration, the shipped presets and the stored fragment."""
    return ConfigView(
        config=resolve_config(deps).model_dump(mode="json"),
        presets=preset_names(deps),
        defaults=admin_fragment(deps),
    )


@router.get("/config")
def get_config(
    _: User = Depends(require_role(Role.ADMIN)), deps: Any = Depends(get_deps)
) -> ConfigView:
    return _view(deps)


@router.put("/config")
def put_config(
    body: ConfigBody,
    user: User = Depends(require_role(Role.ADMIN)),
    deps: Any = Depends(get_deps),
) -> ConfigView:
    try:
        load_config(body.config)
    except ValidationError as exc:
        raise ConfigError(f"invalid default configuration fragment: {exc}") from exc

    deps.state_store.save_admin_defaults(
        AdminDefaults(config=body.config, updated_by=user.id, updated_at=deps.clock.now())
    )
    return _view(deps)
