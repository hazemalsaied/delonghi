"""`Storage` port: artifacts addressed by logical path (ARCH-20)."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from pydantic import AwareDatetime
from pydantic import Field as PydanticField

from delonghi.core.models.base import CoreModel


class ArtifactInfo(CoreModel):
    """Size and last write time of an artifact (for `delonghi artifacts`, CLI-05)."""

    path: str
    size: int = PydanticField(ge=0)
    updated_at: AwareDatetime


@runtime_checkable
class Storage(Protocol):
    """Artifact storage. Paths are logical and relative, e.g. `runs/{slug}/v1/05_extract/pages.jsonl`.

    `read` raises `ArtifactNotFoundError` for a missing path.
    """

    def read(self, path: str) -> bytes: ...

    def write(self, path: str, data: bytes) -> None: ...

    def exists(self, path: str) -> bool: ...

    def list(self, prefix: str) -> list[str]:
        """Paths starting with `prefix`, sorted."""
        ...

    def info(self, path: str) -> ArtifactInfo:
        """Size and last write time; `ArtifactNotFoundError` for a missing path."""
        ...


def check_logical_path(path: str) -> str:
    """Reject absolute paths, empty segments and `..`. Shared by every adapter."""
    segments = path.split("/")
    if not path or path.startswith("/") or any(s in {"", ".", ".."} for s in segments):
        raise ValueError(f"not a logical artifact path: {path!r}")
    return path
