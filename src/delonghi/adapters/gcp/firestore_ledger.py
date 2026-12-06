"""`UsageLedger` port backed by Firestore (ARCH-03, DATA-11, DATA-12, ADR-006)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel

from delonghi.core.errors import StateDocumentTooLargeError
from delonghi.core.models import UsageRecord

_MAX_DOCUMENT_BYTES = 900 * 1024  # DATA-12
_COLLECTION = "usage_records"


def _check_size(model: BaseModel) -> None:
    """Reject a document above 900 KiB (DATA-12), measured as serialized JSON bytes.

    This is an approximation: Firestore's own on-disk encoding (field names,
    index overhead) is slightly larger than the raw JSON. The 900 KiB threshold
    already leaves margin under Firestore's real 1 MiB document limit, so this
    stays a safe, if not exact, proxy for the actual stored size.
    """
    size = len(model.model_dump_json().encode("utf-8"))
    if size > _MAX_DOCUMENT_BYTES:
        raise StateDocumentTooLargeError(
            f"Firestore document exceeds 900 KiB ({size} bytes, DATA-12)"
        )


class FirestoreUsageLedger:
    """Usage records as Firestore documents, one per model call (ADR-006)."""

    def __init__(self, client: Any) -> None:
        self._client = client

    def record(self, record: UsageRecord) -> str:
        _check_size(record)
        collection = self._client.collection(_COLLECTION)
        seq = len(list(collection.stream())) + 1
        record_id = f"usage-{seq}"
        collection.document(record_id).set(record.model_dump(mode="json"))
        return record_id

    def list_records(
        self,
        *,
        slug: str | None = None,
        version: int | None = None,
        since: datetime | None = None,
    ) -> list[UsageRecord]:
        snapshots = sorted(
            self._client.collection(_COLLECTION).stream(),
            key=lambda snapshot: int(snapshot.id.rsplit("-", 1)[1]),
        )
        records = [UsageRecord.model_validate(snapshot.to_dict()) for snapshot in snapshots]
        return [
            r
            for r in records
            if (slug is None or r.slug == slug)
            and (version is None or r.version == version)
            and (since is None or r.timestamp >= since)
        ]
