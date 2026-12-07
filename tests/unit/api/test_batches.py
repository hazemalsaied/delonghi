"""Vérifie ROLE-04, ARCH-40, ARCH-06, SEQ-10 : `POST /batches` crée un job par
document avec un `batch_id` commun et publie un `ingestion.requested` par job ;
`POST /batches/{id}/validate` valide plusieurs documents du batch en une action.

Conventions retenues pour l'implémentation (routes non encore écrites) :
- `POST /batches` répond 201 avec `{"batch_id": str, "jobs": [{"job_id", "slug"}, …]}` ;
- `POST /batches/{id}/validate` répond 200 avec `{"validated": [slug, …]}`.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from delonghi.core.models import IngestionJob, JobStep, SummaryPlan
from delonghi.core.models.enums import (
    DocumentState,
    JobMode,
    LlmSchedule,
    ReviewGate,
    Role,
    Sequence,
    StepStatus,
    SummaryStrategy,
)
from delonghi.core.models.provenance import Provenance
from delonghi.core.steps import SEQUENCE_B
from tests.fakes import FakeClock, FakeEventPublisher, FakeStateStore
from tests.unit.api.conftest import (
    FakeSignedStorage,
    auth_header,
    register_book,
    register_user,
)

RUNNING_OR_FINISHED = {StepStatus.RUNNING, StepStatus.DONE, StepStatus.FAILED}


def _post_batch(client: TestClient, storage: FakeSignedStorage, uid: str):  # type: ignore[no-untyped-def]
    storage.write("uploads/a.pdf", b"%PDF-1.7 a")
    storage.write("uploads/b.pdf", b"%PDF-1.7 b")
    return client.post(
        "/batches",
        json={
            "items": [
                {"upload_uri": "uploads/a.pdf", "original_filename": "premier.pdf"},
                {"upload_uri": "uploads/b.pdf", "original_filename": "second.pdf"},
            ],
            "llm_schedule": "off_peak",
        },
        headers=auth_header(uid),
    )


def test_post_batches_creates_one_job_per_document(
    client: TestClient, fake_state_store: FakeStateStore, fake_storage: FakeSignedStorage
) -> None:
    """Vérifie ROLE-04, ARCH-40 : `POST /batches` crée un job par document, tous en mode `batch` et porteurs du même `batch_id`."""
    register_user(fake_state_store, "owner-1", Role.BATCH)

    response = _post_batch(client, fake_storage, "owner-1")

    assert response.status_code == 201, response.text
    body = response.json()
    assert len(body["jobs"]) == 2
    jobs = fake_state_store.list_jobs()
    assert len(jobs) == 2
    assert {job.batch_id for job in jobs} == {body["batch_id"]}
    assert all(job.mode is JobMode.BATCH for job in jobs)
    assert all(job.llm_schedule is LlmSchedule.OFF_PEAK for job in jobs)
    assert {book.slug for book in fake_state_store.list_books()} == {job.slug for job in jobs}


def test_post_batches_publishes_one_event_per_job(
    client: TestClient,
    fake_state_store: FakeStateStore,
    fake_storage: FakeSignedStorage,
    fake_event_publisher: FakeEventPublisher,
) -> None:
    """Vérifie ARCH-40, EVT-01 : un `ingestion.requested` est publié par job, avec son `job_id`."""
    register_user(fake_state_store, "owner-1", Role.BATCH)

    response = _post_batch(client, fake_storage, "owner-1")

    events = fake_event_publisher.events
    assert [event.event for event in events] == ["ingestion.requested"] * 2
    assert {event.payload["job_id"] for event in events} == {
        job["job_id"] for job in response.json()["jobs"]
    }


def test_post_batches_does_not_run_any_step(
    client: TestClient, fake_state_store: FakeStateStore, fake_storage: FakeSignedStorage
) -> None:
    """Vérifie ARCH-06, ARCH-40 : la route répond sans exécuter d'étape ; les documents restent `analysis_pending`."""
    register_user(fake_state_store, "owner-1", Role.BATCH)

    assert _post_batch(client, fake_storage, "owner-1").status_code == 201

    assert all(
        book.state is DocumentState.ANALYSIS_PENDING for book in fake_state_store.list_books()
    )
    for job in fake_state_store.list_jobs():
        assert all(entry.started_at is None for entry in job.steps)
        assert all(entry.status not in RUNNING_OR_FINISHED for entry in job.steps)


@pytest.mark.parametrize(
    "role,expected",
    [(Role.TESTER, 403), (Role.ONESHOT, 403), (Role.BATCH, 201), (Role.ADMIN, 201)],
)
def test_post_batches_requires_batch(
    client: TestClient,
    fake_state_store: FakeStateStore,
    fake_storage: FakeSignedStorage,
    role: Role,
    expected: int,
) -> None:
    """Vérifie ROLE-04, API-03 : seuls les rôles `batch` et au-delà peuvent lancer une ingestion Batch."""
    register_user(fake_state_store, "caller", role)

    response = _post_batch(client, fake_storage, "caller")

    assert response.status_code == expected, response.text


def _plan() -> SummaryPlan:
    return SummaryPlan(strategy=SummaryStrategy.CHAPTERS, rationale="r", source=Provenance.MANUAL)


def _batch_awaiting_validation(
    fake_state_store: FakeStateStore, fake_clock: FakeClock, *, owner: str
) -> None:
    for index, slug in enumerate(("premier-11111111", "second-22222222"), start=1):
        register_book(
            fake_state_store,
            slug,
            owner,
            state=DocumentState.AWAITING_VALIDATION,
            summary_plan=_plan(),
        )
        fake_state_store.save_job(
            IngestionJob(
                id=f"job-{index}",
                slug=slug,
                version=1,
                user_id=owner,
                mode=JobMode.BATCH,
                batch_id="batch-1",
                llm_schedule=LlmSchedule.OFF_PEAK,
                review_gate=ReviewGate.REQUIRED,
                status=StepStatus.PENDING,
                sequence=Sequence.A,
                steps=[JobStep(step=step) for step in SEQUENCE_B],
                created_at=fake_clock.now(),
            )
        )


def test_batch_validate_validates_every_listed_document(
    client: TestClient, fake_state_store: FakeStateStore, fake_clock: FakeClock
) -> None:
    """Vérifie SEQ-10, SEQ-05 : la validation groupée valide chaque slug fourni, enregistre l'auteur et l'horodatage et passe les documents à `generation_scheduled`."""
    register_user(fake_state_store, "owner-1", Role.BATCH)
    _batch_awaiting_validation(fake_state_store, fake_clock, owner="owner-1")

    response = client.post(
        "/batches/batch-1/validate",
        json={"slugs": ["premier-11111111", "second-22222222"]},
        headers=auth_header("owner-1"),
    )

    assert response.status_code == 200, response.text
    for slug in ("premier-11111111", "second-22222222"):
        book = fake_state_store.get_book(slug)
        assert book is not None
        assert book.state is DocumentState.GENERATION_SCHEDULED
        assert book.validation.validated_by == "owner-1"
        assert book.validation.validated_at == fake_clock.now()


def test_batch_validate_publishes_both_events_in_order(
    client: TestClient,
    fake_state_store: FakeStateStore,
    fake_clock: FakeClock,
    fake_event_publisher: FakeEventPublisher,
) -> None:
    """Vérifie SEQ-10, SEQ-07, EVT-01 : pour chaque slug validé, `analysis.validated` est publié puis `generation.requested`."""
    register_user(fake_state_store, "owner-1", Role.BATCH)
    _batch_awaiting_validation(fake_state_store, fake_clock, owner="owner-1")

    client.post(
        "/batches/batch-1/validate",
        json={"slugs": ["premier-11111111", "second-22222222"]},
        headers=auth_header("owner-1"),
    )

    per_slug: dict[str, list[str]] = {}
    for event in fake_event_publisher.events:
        per_slug.setdefault(event.slug, []).append(event.event)
    assert per_slug == {
        "premier-11111111": ["analysis.validated", "generation.requested"],
        "second-22222222": ["analysis.validated", "generation.requested"],
    }


def test_batch_validate_does_not_run_any_step(
    client: TestClient, fake_state_store: FakeStateStore, fake_clock: FakeClock
) -> None:
    """Vérifie ARCH-06 : la validation groupée n'exécute aucune étape de la séquence B dans le cycle de la requête."""
    register_user(fake_state_store, "owner-1", Role.BATCH)
    _batch_awaiting_validation(fake_state_store, fake_clock, owner="owner-1")

    response = client.post(
        "/batches/batch-1/validate",
        json={"slugs": ["premier-11111111", "second-22222222"]},
        headers=auth_header("owner-1"),
    )

    assert response.status_code == 200, response.text
    for job in fake_state_store.list_jobs():
        assert all(entry.started_at is None for entry in job.steps)
        assert all(entry.status not in RUNNING_OR_FINISHED for entry in job.steps)


@pytest.mark.parametrize(
    "role,expected",
    [(Role.TESTER, 403), (Role.ONESHOT, 403), (Role.BATCH, 200), (Role.ADMIN, 200)],
)
def test_batch_validate_requires_batch(
    client: TestClient,
    fake_state_store: FakeStateStore,
    fake_clock: FakeClock,
    role: Role,
    expected: int,
) -> None:
    """Vérifie SEQ-10, API-03 : la validation groupée est réservée aux rôles `batch` et au-delà."""
    register_user(fake_state_store, "caller", role)
    _batch_awaiting_validation(fake_state_store, fake_clock, owner="caller")

    response = client.post(
        "/batches/batch-1/validate",
        json={"slugs": ["premier-11111111"]},
        headers=auth_header("caller"),
    )

    assert response.status_code == expected, response.text


def test_batch_validate_refuses_a_slug_outside_the_batch(
    client: TestClient,
    fake_state_store: FakeStateStore,
    fake_clock: FakeClock,
    fake_event_publisher: FakeEventPublisher,
) -> None:
    """Vérifie SEQ-10, ROLE-13 : un slug qui n'appartient pas au batch est refusé (404) et aucun événement n'est publié."""
    register_user(fake_state_store, "owner-1", Role.BATCH)
    _batch_awaiting_validation(fake_state_store, fake_clock, owner="owner-1")
    register_book(
        fake_state_store,
        "hors-batch-33333333",
        "owner-1",
        state=DocumentState.AWAITING_VALIDATION,
    )

    response = client.post(
        "/batches/batch-1/validate",
        json={"slugs": ["hors-batch-33333333"]},
        headers=auth_header("owner-1"),
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "DOCUMENT_NOT_FOUND"
    assert fake_event_publisher.events == []


def test_batch_validate_on_another_users_batch_is_not_found(
    client: TestClient, fake_state_store: FakeStateStore, fake_clock: FakeClock
) -> None:
    """Vérifie ROLE-13 : un utilisateur `batch` ne valide pas les documents du batch d'un autre utilisateur (404)."""
    register_user(fake_state_store, "caller", Role.BATCH)
    register_user(fake_state_store, "owner-2", Role.BATCH)
    _batch_awaiting_validation(fake_state_store, fake_clock, owner="owner-2")

    response = client.post(
        "/batches/batch-1/validate",
        json={"slugs": ["premier-11111111"]},
        headers=auth_header("caller"),
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] in {"DOCUMENT_NOT_FOUND", "JOB_NOT_FOUND"}


def test_post_batches_defaults_the_schedule_to_off_peak(
    client: TestClient, fake_state_store: FakeStateStore, fake_storage: FakeSignedStorage
) -> None:
    """Vérifie SCH-07 : sans `llm_schedule` explicite, les jobs d'un Batch sont planifiés `off_peak`."""
    register_user(fake_state_store, "owner-1", Role.BATCH)
    fake_storage.write("uploads/a.pdf", b"%PDF-1.7 a")

    response = client.post(
        "/batches",
        json={"items": [{"upload_uri": "uploads/a.pdf", "original_filename": "premier.pdf"}]},
        headers=auth_header("owner-1"),
    )

    assert response.status_code == 201, response.text
    assert all(job.llm_schedule is LlmSchedule.OFF_PEAK for job in fake_state_store.list_jobs())
