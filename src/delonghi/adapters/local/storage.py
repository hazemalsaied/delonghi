"""`LocalStorage`: artifacts on the local file system (ARCH-02, GEN-10).

Logical paths start with `runs/`; that prefix maps to the runs directory
(`--runs-dir`, `./runs` by default, CLI-02). Writes are atomic: a temporary file
in the target folder, then a rename, so a crash never leaves a half-written artifact.
"""

from __future__ import annotations

import os
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from delonghi.core.errors import ArtifactNotFoundError
from delonghi.core.paths import RUNS_ROOT
from delonghi.core.ports import ArtifactInfo, check_logical_path

_PREFIX = f"{RUNS_ROOT}/"


class LocalStorage:
    def __init__(self, runs_dir: Path | str = RUNS_ROOT) -> None:
        self.runs_dir = Path(runs_dir)

    def _resolve(self, path: str) -> Path:
        check_logical_path(path)
        if not path.startswith(_PREFIX):
            raise ValueError(f"logical path must start with {_PREFIX!r}: {path!r}")
        return self.runs_dir.joinpath(*path[len(_PREFIX) :].split("/"))

    def read(self, path: str) -> bytes:
        target = self._resolve(path)
        try:
            return target.read_bytes()
        except (FileNotFoundError, IsADirectoryError, NotADirectoryError):
            raise ArtifactNotFoundError(f"no artifact at {path}") from None

    def write(self, path: str, data: bytes) -> None:
        target = self._resolve(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=target.parent, prefix=f".{target.name}.", suffix=".tmp")
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp, target)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise

    def exists(self, path: str) -> bool:
        return self._resolve(path).is_file()

    def list(self, prefix: str) -> list[str]:
        if prefix.startswith(_PREFIX):
            relative = prefix[len(_PREFIX) :]
            start = self.runs_dir.joinpath(*relative.split("/")[:-1])
        elif _PREFIX.startswith(prefix):
            start = self.runs_dir
        else:
            return []
        if not start.is_dir():
            return []
        found = (
            _PREFIX + file.relative_to(self.runs_dir).as_posix()
            for file in start.rglob("*")
            if file.is_file() and not file.name.startswith(".")
        )
        return sorted(path for path in found if path.startswith(prefix))

    def info(self, path: str) -> ArtifactInfo:
        target = self._resolve(path)
        if not target.is_file():
            raise ArtifactNotFoundError(f"no artifact at {path}")
        stat = target.stat()
        return ArtifactInfo(
            path=path,
            size=stat.st_size,
            updated_at=datetime.fromtimestamp(stat.st_mtime, tz=UTC),
        )
