"""In-memory stand-ins for the `google-cloud-storage`, `google-cloud-firestore` and
`google-cloud-pubsub` SDKs, used to unit-test `delonghi.adapters.gcp.*` without any
network call (QA-06). These are *not* the real SDK clients: they only expose the
subset of the real API that the GCP adapters of T-041 are expected to call.

Real end-to-end behaviour against the actual SDKs and local emulators is covered
separately by `tests/integration/test_gcp_emulators.py`.
"""

from __future__ import annotations

import operator
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

# --- fake Cloud Storage ----------------------------------------------------------------------


@dataclass
class FakeBlob:
    """Mimics `google.cloud.storage.Blob` for a single object."""

    client: FakeGcsClient
    bucket: FakeBucket
    name: str

    def upload_from_string(self, data: bytes, content_type: str | None = None) -> None:
        self.client._objects[(self.bucket.name, self.name)] = (data, self.client._now())

    def download_as_bytes(self) -> bytes:
        data, _ = self.client._objects[(self.bucket.name, self.name)]
        return data

    def exists(self, client: Any = None) -> bool:
        return (self.bucket.name, self.name) in self.client._objects

    def reload(self) -> None:
        if (self.bucket.name, self.name) not in self.client._objects:
            from google.api_core.exceptions import NotFound

            raise NotFound(self.name)  # type: ignore[no-untyped-call]

    @property
    def size(self) -> int:
        data, _ = self.client._objects[(self.bucket.name, self.name)]
        return len(data)

    @property
    def updated(self) -> datetime:
        _, updated = self.client._objects[(self.bucket.name, self.name)]
        return updated

    def generate_signed_url(
        self, expiration: timedelta, method: str = "GET", version: str = "v4"
    ) -> str:
        return (
            f"https://storage.example.invalid/{self.bucket.name}/{self.name}"
            f"?expires={int(expiration.total_seconds())}&method={method}"
        )


@dataclass
class FakeBucket:
    """Mimics `google.cloud.storage.Bucket`."""

    client: FakeGcsClient
    name: str

    def blob(self, name: str) -> FakeBlob:
        return FakeBlob(client=self.client, bucket=self, name=name)


@dataclass
class FakeGcsClient:
    """Mimics `google.cloud.storage.Client`: records objects per `(bucket, name)`."""

    _objects: dict[tuple[str, str], tuple[bytes, datetime]] = field(default_factory=dict)
    _clock: Callable[[], datetime] = field(default=lambda: datetime.now(UTC))

    def _now(self) -> datetime:
        return self._clock()

    def bucket(self, name: str) -> FakeBucket:
        return FakeBucket(client=self, name=name)

    def list_blobs(self, bucket: FakeBucket, prefix: str = "") -> Iterator[FakeBlob]:
        for bucket_name, blob_name in sorted(self._objects):
            if bucket_name == bucket.name and blob_name.startswith(prefix):
                yield FakeBlob(client=self, bucket=bucket, name=blob_name)


# --- fake Firestore ----------------------------------------------------------------------------


_OPS: dict[str, Callable[[Any, Any], bool]] = {
    "==": operator.eq,
    ">=": operator.ge,
    "<=": operator.le,
    ">": operator.gt,
    "<": operator.lt,
}


@dataclass
class FakeFirestoreSnapshot:
    id: str
    _data: dict[str, Any] | None

    @property
    def exists(self) -> bool:
        return self._data is not None

    def to_dict(self) -> dict[str, Any] | None:
        return None if self._data is None else dict(self._data)


@dataclass
class FakeFirestoreDocument:
    collection: FakeFirestoreCollection
    id: str

    def set(self, data: dict[str, Any]) -> None:
        self.collection._docs[self.id] = dict(data)

    def get(self) -> FakeFirestoreSnapshot:
        return FakeFirestoreSnapshot(id=self.id, _data=self.collection._docs.get(self.id))

    def delete(self) -> None:
        self.collection._docs.pop(self.id, None)


@dataclass
class FakeFirestoreQuery:
    collection: FakeFirestoreCollection
    filters: list[tuple[str, str, Any]] = field(default_factory=list)

    def where(self, field: str, op: str, value: Any) -> FakeFirestoreQuery:
        return FakeFirestoreQuery(self.collection, [*self.filters, (field, op, value)])

    def stream(self) -> Iterator[FakeFirestoreSnapshot]:
        for doc_id, data in sorted(self.collection._docs.items()):
            if all(_OPS[op](data.get(field), value) for field, op, value in self.filters):
                yield FakeFirestoreSnapshot(id=doc_id, _data=data)


@dataclass
class FakeFirestoreCollection:
    client: FakeFirestoreClient
    name: str
    _docs: dict[str, dict[str, Any]] = field(default_factory=dict)

    def document(self, doc_id: str) -> FakeFirestoreDocument:
        return FakeFirestoreDocument(collection=self, id=doc_id)

    def where(self, field: str, op: str, value: Any) -> FakeFirestoreQuery:
        return FakeFirestoreQuery(self).where(field, op, value)

    def stream(self) -> Iterator[FakeFirestoreSnapshot]:
        return FakeFirestoreQuery(self).stream()


@dataclass
class FakeFirestoreClient:
    """Mimics `google.cloud.firestore.Client`: one `FakeFirestoreCollection` per name."""

    _collections: dict[str, FakeFirestoreCollection] = field(default_factory=dict)

    def collection(self, name: str) -> FakeFirestoreCollection:
        if name not in self._collections:
            self._collections[name] = FakeFirestoreCollection(client=self, name=name)
        return self._collections[name]


# --- fake Pub/Sub --------------------------------------------------------------------------


@dataclass
class PublishedMessage:
    topic: str
    data: bytes


@dataclass
class FakePubsubPublisherClient:
    """Mimics `google.cloud.pubsub_v1.PublisherClient`."""

    published: list[PublishedMessage] = field(default_factory=list)

    def topic_path(self, project: str, topic: str) -> str:
        return f"projects/{project}/topics/{topic}"

    def publish(self, topic: str, data: bytes, **attrs: str) -> _FakeFuture:
        self.published.append(PublishedMessage(topic=topic, data=data))
        return _FakeFuture()


@dataclass
class _FakeFuture:
    def result(self, timeout: float | None = None) -> str:
        return "fake-message-id"


def make_gcs_client(now: datetime | None = None) -> FakeGcsClient:
    client = FakeGcsClient()
    if now is not None:
        client._clock = lambda: now
    return client
