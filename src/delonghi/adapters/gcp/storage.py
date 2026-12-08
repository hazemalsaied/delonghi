"""`Storage` port backed by Cloud Storage (ARCH-03, DATA-10, NFR-20, ADR-006).

Logical paths are used directly as blob names, so no path translation is needed
beyond the same validation every `Storage` adapter applies (`check_logical_path`).
The bucket holds both pipeline artifacts (`runs/...`, NAM-10) and pre-ingestion
uploads (`uploads/...`, T-042's `POST /uploads`) and the handled-delivery markers of
the Pub/Sub trigger (`triggers/...`, API-06): `_ALLOWED_PREFIXES` lists them all.

These prefixes are deliberately duplicated as literals instead of importing
`delonghi.core.paths.RUNS_ROOT`: this adapter keeps to
`delonghi.core.{ports,errors,models}` only (enforced by
`tests/unit/adapters/gcp/test_arch.py`), stricter than ARCH-01 requires, to keep
every GCP adapter's dependency surface on the core trivially auditable. If
`RUNS_ROOT` ever changes, update this literal too.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any, Literal

from google.api_core.exceptions import NotFound

from delonghi.core.errors import ArtifactNotFoundError
from delonghi.core.ports import ArtifactInfo, check_logical_path

_ALLOWED_PREFIXES = ("runs/", "uploads/", "triggers/")
_MAX_SIGNED_URL_EXPIRY = timedelta(minutes=15)


class GcsStorage:
    """Artifacts stored as Cloud Storage objects, one blob per logical path."""

    def __init__(self, client: Any, bucket_name: str) -> None:
        self._client = client
        self._bucket = client.bucket(bucket_name)

    def _blob(self, path: str) -> Any:
        check_logical_path(path)
        if not path.startswith(_ALLOWED_PREFIXES):
            raise ValueError(f"logical path must start with one of {_ALLOWED_PREFIXES}: {path!r}")
        return self._bucket.blob(path)

    def read(self, path: str) -> bytes:
        blob = self._blob(path)
        if not blob.exists():
            raise ArtifactNotFoundError(f"no artifact at {path}")
        return blob.download_as_bytes()

    def write(self, path: str, data: bytes) -> None:
        self._blob(path).upload_from_string(bytes(data))

    def exists(self, path: str) -> bool:
        return bool(self._blob(path).exists())

    def list(self, prefix: str) -> list[str]:
        return sorted(blob.name for blob in self._client.list_blobs(self._bucket, prefix=prefix))

    def info(self, path: str) -> ArtifactInfo:
        blob = self._blob(path)
        try:
            blob.reload()
        except NotFound:
            raise ArtifactNotFoundError(f"no artifact at {path}") from None
        return ArtifactInfo(path=path, size=blob.size, updated_at=blob.updated)

    def signed_url(
        self,
        path: str,
        *,
        expires_in: timedelta = _MAX_SIGNED_URL_EXPIRY,
        method: Literal["GET", "PUT"] = "GET",
    ) -> str:
        """Time-limited URL (NFR-20): at most 15 minutes, `GET` to read or `PUT` to upload."""
        if expires_in > _MAX_SIGNED_URL_EXPIRY:
            raise ValueError(f"expires_in must not exceed {_MAX_SIGNED_URL_EXPIRY} (NFR-20)")
        blob = self._blob(path)
        return str(blob.generate_signed_url(expiration=expires_in, method=method, version="v4"))
