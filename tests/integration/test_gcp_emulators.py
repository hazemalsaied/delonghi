"""Adaptateurs GCP contre de vrais émulateurs locaux (DATA-10, DATA-11, DATA-12, NFR-20).

Ces tests utilisent les vrais clients `google.cloud.storage` / `google.cloud.firestore` /
`google.cloud.pubsub_v1`, pointés vers un émulateur local via les variables d'environnement
standard (`STORAGE_EMULATOR_HOST`, `FIRESTORE_EMULATOR_HOST`, `PUBSUB_EMULATOR_HOST`).

Ils ne sont pas marqués `@pytest.mark.live` (QA-06) : il ne s'agit pas d'un appel réseau
externe facturé, mais d'un émulateur local absent de cet environnement. Lancer, par
exemple :

    gcloud emulators firestore start --host-port=localhost:8080 &
    FIRESTORE_EMULATOR_HOST=localhost:8080 uv run pytest tests/integration/test_gcp_emulators.py

NFR-21 (règles Firestore/IAM) n'est pas testable depuis ce module : voir
`tests/unit/test_infra.py` (T-040) pour la vérification Terraform correspondante.
"""

from __future__ import annotations

import os
from datetime import UTC, datetime

import pytest

from delonghi.core.errors import ArtifactNotFoundError

GCS_EMULATOR = os.environ.get("STORAGE_EMULATOR_HOST")
FIRESTORE_EMULATOR = os.environ.get("FIRESTORE_EMULATOR_HOST")
PUBSUB_EMULATOR = os.environ.get("PUBSUB_EMULATOR_HOST")

NOW = datetime(2026, 1, 5, 12, 0, tzinfo=UTC)


@pytest.mark.skipif(not GCS_EMULATOR, reason="STORAGE_EMULATOR_HOST not set")
def test_gcs_storage_round_trip_on_emulator() -> None:
    """Vérifie DATA-10 : `GcsStorage` lit et écrit via le SDK réel contre l'émulateur Cloud Storage."""
    from google.cloud import storage

    from delonghi.adapters.gcp.storage import GcsStorage

    client = storage.Client()
    bucket_name = os.environ.get("DELONGHI_TEST_BUCKET", "delonghi-emulator-test")
    client.bucket(bucket_name).create()
    adapter = GcsStorage(client, bucket_name)

    path = "runs/le-petit-prince-a71c0e94/book.json"
    adapter.write(path, b'{"slug": "le-petit-prince-a71c0e94"}')

    assert adapter.exists(path)
    assert adapter.read(path) == b'{"slug": "le-petit-prince-a71c0e94"}'
    with pytest.raises(ArtifactNotFoundError):
        adapter.read("runs/absent-doc-00000000/book.json")


@pytest.mark.skipif(not FIRESTORE_EMULATOR, reason="FIRESTORE_EMULATOR_HOST not set")
def test_firestore_state_store_round_trip_on_emulator() -> None:
    """Vérifie DATA-11 : `FirestoreStateStore` lit et écrit via le SDK réel contre l'émulateur Firestore."""
    from google.cloud import firestore

    from delonghi.adapters.gcp.firestore_state import FirestoreStateStore
    from delonghi.core.models import Book, DocumentState

    client = firestore.Client()
    store = FirestoreStateStore(client)

    book = Book(
        slug="le-petit-prince-a71c0e94",
        sha256="a" * 64,
        original_filename="le-petit-prince.pdf",
        owner_id="u1",
        state=DocumentState.ANALYSIS_PENDING,
    )
    store.save_book(book)

    assert store.get_book(book.slug) == book
    assert store.get_book("absent-doc-00000000") is None


@pytest.mark.skipif(not FIRESTORE_EMULATOR, reason="FIRESTORE_EMULATOR_HOST not set")
def test_firestore_state_store_rejects_oversized_document_on_emulator() -> None:
    """Vérifie DATA-12 : l'émulateur Firestore confirme le refus d'un document de plus de 900 Kio."""
    from google.cloud import firestore

    from delonghi.adapters.gcp.firestore_state import FirestoreStateStore
    from delonghi.core.errors import StateDocumentTooLargeError
    from delonghi.core.models import Book, DocumentState

    client = firestore.Client()
    store = FirestoreStateStore(client)

    book = Book(
        slug="gros-document-00000000",
        sha256="a" * 64,
        original_filename="x" * (921_600 + 1) + ".pdf",
        owner_id="u1",
        state=DocumentState.ANALYSIS_PENDING,
    )

    with pytest.raises(StateDocumentTooLargeError):
        store.save_book(book)


@pytest.mark.skipif(not PUBSUB_EMULATOR, reason="PUBSUB_EMULATOR_HOST not set")
def test_pubsub_event_publisher_publishes_on_emulator() -> None:
    """Vérifie ARCH-28, EVT-01 : `PubsubEventPublisher` publie réellement sur l'émulateur Pub/Sub."""
    from google.cloud import pubsub_v1

    from delonghi.adapters.gcp.pubsub import PubsubEventPublisher
    from delonghi.core.ports import Event

    project_id = os.environ.get("GOOGLE_CLOUD_PROJECT", "delonghi-emulator-test")
    publisher_client = pubsub_v1.PublisherClient()
    topic_path = publisher_client.topic_path(project_id, "book-ingested")
    publisher_client.create_topic(name=topic_path)

    publisher = PubsubEventPublisher(publisher_client, project_id)
    event = Event(
        event="book.ingested", slug="le-petit-prince-a71c0e94", version=1, timestamp=NOW, payload={}
    )

    publisher.publish(event)  # Must not raise; no local way to pull and assert on content here.
