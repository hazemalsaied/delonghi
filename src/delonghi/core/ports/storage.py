"""`Storage` port: artifacts addressed by logical path (ARCH-20)."""

from __future__ import annotations

from typing import Protocol, runtime_checkable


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


def check_logical_path(path: str) -> str:
    """Reject absolute paths, empty segments and `..`. Shared by every adapter."""
    segments = path.split("/")
    if not path or path.startswith("/") or any(s in {"", ".", ".."} for s in segments):
        raise ValueError(f"not a logical artifact path: {path!r}")
    return path
