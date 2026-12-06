"""`FirestoreStateStore` (DATA-11, DATA-12): `StateStore` port backed by Firestore (ADR-006).

Isolated with a fake Firestore client (`tests/fakes/gcp.py`): no network call (QA-06).
Same contract as `tests/contracts/test_state_store_contract.py` and the local
`SqliteStateStore` (`src/delonghi/adapters/local/state_store.py`).

Expected signature (not yet implemented):
    class FirestoreStateStore:
        def __init__(self, client: firestore.Client) -> None: ...
        # implements delonghi.core.ports.state_store.StateStore
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from delonghi.core.models import (
    Book,
    DocumentState,
    IngestionJob,
    IngestionRequest,
    JobMode,
    JobStep,
    LlmSchedule,
    RequestStatus,
    ReviewGate,
    Sequence,
    StepError,
    StepStatus,
    User,
)
from delonghi.core.models.jobs import RightsDeclaration
from delonghi.core.ports import StateStore
from tests.fakes.gcp import FakeFirestoreClient

NOW = datetime(2026, 1, 5, 12, 0, tzinfo=UTC)


def _store() -> object:
    from delonghi.adapters.gcp.firestore_state import FirestoreStateStore

    return FirestoreStateStore(FakeFirestoreClient())


def _book(
    slug: str, owner: str = "u1", state: DocumentState = DocumentState.ANALYSIS_PENDING
) -> Book:
    return Book(
        slug=slug, sha256="a" * 64, original_filename=f"{slug}.pdf", owner_id=owner, state=state
    )


def _job(job_id: str, slug: str, status: StepStatus = StepStatus.PENDING) -> IngestionJob:
    return IngestionJob(
        id=job_id,
        slug=slug,
        version=1,
        user_id="u1",
        mode=JobMode.ONESHOT,
        llm_schedule=LlmSchedule.NOW,
        review_gate=ReviewGate.REQUIRED,
        status=status,
        sequence=Sequence.A,
        steps=[JobStep(step="P0"), JobStep(step="P1")],
        created_at=NOW,
    )


def _request(
    request_id: str, user: str, status: RequestStatus = RequestStatus.PENDING
) -> IngestionRequest:
    return IngestionRequest(
        id=request_id,
        user_id=user,
        upload_uri=f"uploads/{request_id}.pdf",
        rights_declaration=RightsDeclaration(text="Je détiens les droits.", declared_at=NOW),
        status=status,
    )


def _user(user_id: str) -> User:
    return User(
        id=user_id, email=f"{user_id}@example.invalid", display_name=user_id, created_at=NOW
    )


def test_firestore_state_store_implements_state_store_protocol() -> None:
    """Vérifie DATA-11, ARCH-03 : `FirestoreStateStore` est une implémentation du port `StateStore`."""
    assert isinstance(_store(), StateStore)


def test_book_create_get_update() -> None:
    """Vérifie DATA-11 : un document (`Book`) écrit via `FirestoreStateStore` se relit à l'identique."""
    store = _store()
    book = _book("le-petit-prince-a71c0e94")
    store.save_book(book)
    assert store.get_book(book.slug) == book

    updated = book.model_copy(update={"state": DocumentState.AWAITING_VALIDATION})
    store.save_book(updated)
    assert store.get_book(book.slug) == updated


def test_missing_entities_are_none() -> None:
    """Vérifie DATA-11 : une entité absente (document, job, demande, utilisateur) est lue comme `None`."""
    store = _store()
    assert store.get_book("absent-doc-00000000") is None
    assert store.get_job("absent") is None
    assert store.get_request("absent") is None
    assert store.get_user("absent") is None


def test_books_filtered_by_state_and_owner() -> None:
    """Vérifie DATA-11 : les documents se filtrent par état et par propriétaire."""
    store = _store()
    store.save_book(_book("b-doc-00000001", "u1", DocumentState.COMPLETED))
    store.save_book(_book("a-doc-00000002", "u1", DocumentState.AWAITING_VALIDATION))
    store.save_book(_book("c-doc-00000003", "u2", DocumentState.AWAITING_VALIDATION))

    assert {b.slug for b in store.list_books(state=DocumentState.AWAITING_VALIDATION)} == {
        "a-doc-00000002",
        "c-doc-00000003",
    }
    assert {b.slug for b in store.list_books(owner_id="u1")} == {
        "b-doc-00000001",
        "a-doc-00000002",
    }


def test_job_create_get_and_filter_by_slug_and_status() -> None:
    """Vérifie DATA-11 : un job se relit à l'identique et se filtre par document et par statut."""
    store = _store()
    job_a = _job("job-a", "doc-a-00000001", StepStatus.RUNNING)
    job_b = _job("job-b", "doc-b-00000002", StepStatus.DONE)
    store.save_job(job_a)
    store.save_job(job_b)

    assert store.get_job("job-a") == job_a
    assert [j.id for j in store.list_jobs(slug="doc-a-00000001")] == ["job-a"]
    assert [j.id for j in store.list_jobs(status=StepStatus.DONE)] == ["job-b"]


def test_request_create_get_and_filter_by_status_and_user() -> None:
    """Vérifie DATA-11 : une demande d'ingestion se relit à l'identique et se filtre par statut et par utilisateur."""
    store = _store()
    request_a = _request("req-a", "u1", RequestStatus.PENDING)
    request_b = _request("req-b", "u2", RequestStatus.APPROVED)
    store.save_request(request_a)
    store.save_request(request_b)

    assert store.get_request("req-a") == request_a
    assert [r.id for r in store.list_requests(status=RequestStatus.APPROVED)] == ["req-b"]
    assert [r.id for r in store.list_requests(user_id="u1")] == ["req-a"]


def test_user_create_and_get() -> None:
    """Vérifie DATA-11 : un utilisateur écrit via `FirestoreStateStore` se relit à l'identique."""
    store = _store()
    user = _user("u1")
    store.save_user(user)
    assert store.get_user("u1") == user


def test_entities_are_detached_from_internal_state() -> None:
    """Vérifie DATA-11 : l'entité renvoyée par `get_book` est détachée ; la muter ne change pas l'état interne."""
    store = _store()
    book = _book("le-petit-prince-a71c0e94")
    store.save_book(book)

    fetched = store.get_book(book.slug)
    assert fetched is not None
    mutated = fetched.model_copy(update={"state": DocumentState.COMPLETED})

    assert store.get_book(book.slug) is not None
    assert store.get_book(book.slug).state == book.state
    assert mutated.state != store.get_book(book.slug).state


def test_save_book_above_document_size_limit_is_rejected() -> None:
    """Vérifie DATA-12 : un document (`Book`) sérialisé au-delà de 900 Kio est refusé par `save_book`."""
    from delonghi.core.errors import StateDocumentTooLargeError

    store = _store()
    oversized = _book("gros-document-00000000").model_copy(
        update={"original_filename": "x" * (921_600 + 1) + ".pdf"}
    )

    with pytest.raises(StateDocumentTooLargeError) as excinfo:
        store.save_book(oversized)
    assert excinfo.value.code == "STATE_DOCUMENT_TOO_LARGE"


def test_save_job_above_document_size_limit_is_rejected() -> None:
    """Vérifie DATA-12 : un job sérialisé au-delà de 900 Kio est refusé par `save_job`."""
    from delonghi.core.errors import StateDocumentTooLargeError

    store = _store()
    job = _job("job-huge", "doc-huge-00000001")
    huge_error = StepError(code="OVERSIZED", message="x" * (921_600 + 1))
    oversized_steps = [JobStep(step="P0", error=huge_error)]
    oversized = job.model_copy(update={"steps": oversized_steps})

    with pytest.raises(StateDocumentTooLargeError):
        store.save_job(oversized)
