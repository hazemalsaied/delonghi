"""Vérifie NFR-32, ROLE-13, ARCH-40, API-03 : les demandes d'ingestion d'un
`tester`, leur consultation, leur validation et leur refus par un `admin`.

Conventions retenues pour l'implémentation (routes non encore écrites) :
- `POST /requests` répond 201 avec l'entité `IngestionRequest` sérialisée ;
- `POST /requests/{id}/approve` et `/reject` répondent 200 avec l'entité à jour.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from delonghi.core.models import IngestionRequest, RightsDeclaration
from delonghi.core.models.enums import DocumentState, JobMode, RequestStatus, Role, StepStatus
from delonghi.core.steps import SEQUENCE_A, SEQUENCE_B
from tests.fakes import FakeClock, FakeEventPublisher, FakeStateStore
from tests.unit.api.conftest import (
    FakeSignedStorage,
    auth_header,
    expected_slug,
    register_user,
    upload,
)

OTHER_MOMENT = datetime(2001, 1, 1, tzinfo=UTC)


def test_post_request_records_a_server_side_timestamp(
    client: TestClient,
    fake_state_store: FakeStateStore,
    fake_storage: FakeSignedStorage,
    fake_clock: FakeClock,
) -> None:
    """Vérifie NFR-32 : la déclaration de droits est horodatée par le serveur depuis l'horloge, et un `declared_at` fourni par le client est ignoré."""
    register_user(fake_state_store, "tester-1")
    uri = upload(fake_storage)

    response = client.post(
        "/requests",
        json={
            "upload_uri": uri,
            "rights_declaration": {
                "text": "Je détiens les droits de ce document.",
                "declared_at": OTHER_MOMENT.isoformat(),
            },
        },
        headers=auth_header("tester-1"),
    )

    assert response.status_code == 201, response.text
    requests = fake_state_store.list_requests()
    assert len(requests) == 1
    declaration = requests[0].rights_declaration
    assert declaration.text == "Je détiens les droits de ce document."
    assert declaration.declared_at == fake_clock.now()


def test_post_request_starts_pending(
    client: TestClient, fake_state_store: FakeStateStore, fake_storage: FakeSignedStorage
) -> None:
    """Vérifie NFR-32, ROLE-02 : la demande d'un `tester` est créée au statut `pending` et n'exécute aucune ingestion."""
    register_user(fake_state_store, "tester-1")
    uri = upload(fake_storage)

    response = client.post(
        "/requests",
        json={"upload_uri": uri, "rights_declaration": {"text": "domaine public"}},
        headers=auth_header("tester-1"),
    )

    assert response.status_code == 201, response.text
    request = fake_state_store.list_requests()[0]
    assert request.status is RequestStatus.PENDING
    assert request.user_id == "tester-1"
    assert request.job_id is None
    assert fake_state_store.list_jobs() == []
    assert fake_state_store.list_books() == []


def test_post_request_refuses_a_declaration_without_text(
    client: TestClient, fake_state_store: FakeStateStore, fake_storage: FakeSignedStorage
) -> None:
    """Vérifie NFR-32, API-05 : une demande sans déclaration de droits est refusée (422, format d'erreur de l'API)."""
    register_user(fake_state_store, "tester-1")
    uri = upload(fake_storage)

    response = client.post("/requests", json={"upload_uri": uri}, headers=auth_header("tester-1"))

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_post_request_requires_authentication(client: TestClient) -> None:
    """Vérifie API-02 : `POST /requests` exige un jeton valide."""
    response = client.post(
        "/requests", json={"upload_uri": "uploads/x.pdf", "rights_declaration": {"text": "t"}}
    )

    assert response.status_code == 401


def _request(
    fake_state_store: FakeStateStore,
    fake_clock: FakeClock,
    request_id: str,
    user_id: str,
    *,
    upload_uri: str = "uploads/upload-1.pdf",
) -> IngestionRequest:
    request = IngestionRequest(
        id=request_id,
        user_id=user_id,
        upload_uri=upload_uri,
        rights_declaration=RightsDeclaration(text="déclaration", declared_at=fake_clock.now()),
    )
    fake_state_store.save_request(request)
    return request


def test_get_requests_returns_only_own_requests(
    client: TestClient, fake_state_store: FakeStateStore, fake_clock: FakeClock
) -> None:
    """Vérifie ROLE-13 : `GET /requests` ne renvoie à un `tester` que ses propres demandes."""
    register_user(fake_state_store, "tester-1")
    register_user(fake_state_store, "tester-2")
    _request(fake_state_store, fake_clock, "req-1", "tester-1")
    _request(fake_state_store, fake_clock, "req-2", "tester-2")

    response = client.get("/requests", headers=auth_header("tester-1"))

    assert response.status_code == 200, response.text
    assert [item["id"] for item in response.json()] == ["req-1"]


def test_get_requests_returns_every_request_to_an_admin(
    client: TestClient, fake_state_store: FakeStateStore, fake_clock: FakeClock
) -> None:
    """Vérifie ROLE-05, ROLE-13 : un `admin` voit toutes les demandes, de tous les utilisateurs."""
    register_user(fake_state_store, "tester-1")
    register_user(fake_state_store, "root", Role.ADMIN)
    _request(fake_state_store, fake_clock, "req-1", "tester-1")
    _request(fake_state_store, fake_clock, "req-2", "root")

    response = client.get("/requests", headers=auth_header("root"))

    assert response.status_code == 200, response.text
    assert {item["id"] for item in response.json()} == {"req-1", "req-2"}


def test_approve_creates_the_book_and_the_job(
    client: TestClient,
    fake_state_store: FakeStateStore,
    fake_storage: FakeSignedStorage,
    fake_clock: FakeClock,
) -> None:
    """Vérifie ROLE-05, ARCH-40 : l'approbation passe la demande à `approved`, crée le `Book` et l'`IngestionJob` et renseigne `job_id`."""
    register_user(fake_state_store, "tester-1")
    register_user(fake_state_store, "root", Role.ADMIN)
    uri = upload(fake_storage)
    _request(fake_state_store, fake_clock, "req-1", "tester-1", upload_uri=uri)

    response = client.post("/requests/req-1/approve", json={}, headers=auth_header("root"))

    assert response.status_code == 200, response.text
    request = fake_state_store.get_request("req-1")
    assert request is not None
    assert request.status is RequestStatus.APPROVED
    assert request.job_id is not None
    job = fake_state_store.get_job(request.job_id)
    assert job is not None
    assert job.user_id == "tester-1"
    assert job.mode is JobMode.ONESHOT
    assert job.status is StepStatus.PENDING
    assert [entry.step for entry in job.steps] == list(SEQUENCE_A) + list(SEQUENCE_B)
    book = fake_state_store.get_book(job.slug)
    assert book is not None
    assert book.owner_id == "tester-1"
    assert book.state is DocumentState.ANALYSIS_PENDING
    assert book.slug == expected_slug(book.original_filename)


def test_approve_publishes_ingestion_requested(
    client: TestClient,
    fake_state_store: FakeStateStore,
    fake_storage: FakeSignedStorage,
    fake_clock: FakeClock,
    fake_event_publisher: FakeEventPublisher,
) -> None:
    """Vérifie ARCH-40, EVT-01 : l'approbation publie `ingestion.requested` avec le `job_id` créé et n'exécute aucune étape."""
    register_user(fake_state_store, "tester-1")
    register_user(fake_state_store, "root", Role.ADMIN)
    uri = upload(fake_storage)
    _request(fake_state_store, fake_clock, "req-1", "tester-1", upload_uri=uri)

    client.post("/requests/req-1/approve", json={}, headers=auth_header("root"))

    assert [event.event for event in fake_event_publisher.events] == ["ingestion.requested"]
    request = fake_state_store.get_request("req-1")
    assert request is not None
    assert fake_event_publisher.events[0].payload["job_id"] == request.job_id
    job = fake_state_store.get_job(str(request.job_id))
    assert job is not None
    assert all(entry.started_at is None for entry in job.steps)


def test_approve_keeps_the_admin_configuration(
    client: TestClient,
    fake_state_store: FakeStateStore,
    fake_storage: FakeSignedStorage,
    fake_clock: FakeClock,
) -> None:
    """Vérifie ROLE-05, CFG-02 : la configuration éventuellement modifiée par l'admin au moment de l'approbation est enregistrée sur la demande et sur le job."""
    register_user(fake_state_store, "tester-1")
    register_user(fake_state_store, "root", Role.ADMIN)
    uri = upload(fake_storage)
    _request(fake_state_store, fake_clock, "req-1", "tester-1", upload_uri=uri)

    response = client.post(
        "/requests/req-1/approve",
        json={"config": {"steps": {"chunk": {"max_tokens": 256}}}},
        headers=auth_header("root"),
    )

    assert response.status_code == 200, response.text
    request = fake_state_store.get_request("req-1")
    assert request is not None
    job = fake_state_store.get_job(str(request.job_id))
    assert job is not None
    assert job.config["steps"]["chunk"]["max_tokens"] == 256  # type: ignore[index]


def test_reject_sets_the_comment_and_creates_nothing(
    client: TestClient,
    fake_state_store: FakeStateStore,
    fake_clock: FakeClock,
    fake_event_publisher: FakeEventPublisher,
) -> None:
    """Vérifie ROLE-05 : le refus passe la demande à `rejected`, renseigne `admin_comment` et ne crée ni document, ni job, ni événement."""
    register_user(fake_state_store, "tester-1")
    register_user(fake_state_store, "root", Role.ADMIN)
    _request(fake_state_store, fake_clock, "req-1", "tester-1")

    response = client.post(
        "/requests/req-1/reject",
        json={"reason": "droits non établis"},
        headers=auth_header("root"),
    )

    assert response.status_code == 200, response.text
    request = fake_state_store.get_request("req-1")
    assert request is not None
    assert request.status is RequestStatus.REJECTED
    assert request.admin_comment == "droits non établis"
    assert request.job_id is None
    assert fake_state_store.list_jobs() == []
    assert fake_state_store.list_books() == []
    assert fake_event_publisher.events == []


@pytest.mark.parametrize("action", ["approve", "reject"])
@pytest.mark.parametrize("role", [Role.TESTER, Role.ONESHOT, Role.BATCH])
def test_approve_and_reject_require_admin(
    client: TestClient,
    fake_state_store: FakeStateStore,
    fake_clock: FakeClock,
    action: str,
    role: Role,
) -> None:
    """Vérifie ROLE-05, API-03 : seul un `admin` peut valider ou refuser une demande, même sur sa propre demande."""
    register_user(fake_state_store, "caller", role)
    _request(fake_state_store, fake_clock, "req-1", "caller")

    response = client.post(
        f"/requests/req-1/{action}", json={"reason": "non"}, headers=auth_header("caller")
    )

    assert response.status_code == 403, response.text


def test_approve_unknown_request_is_not_found(
    client: TestClient, fake_state_store: FakeStateStore
) -> None:
    """Vérifie API-05 : une demande inconnue renvoie 404 au format d'erreur de l'API."""
    register_user(fake_state_store, "root", Role.ADMIN)

    response = client.post("/requests/nope/approve", json={}, headers=auth_header("root"))

    assert response.status_code == 404
    assert "code" in response.json()["error"]


def test_approve_keeps_the_original_filename_from_the_upload(
    client: TestClient,
    fake_state_store: FakeStateStore,
    fake_storage: FakeSignedStorage,
    fake_clock: FakeClock,
) -> None:
    """Vérifie NAM-06, NAM-01 : le nom de fichier d'origine traverse `POST /uploads`,
    la demande puis l'approbation, et nomme le document — jamais un identifiant opaque."""
    register_user(fake_state_store, "tester-1")
    register_user(fake_state_store, "root", Role.ADMIN)

    created = client.post(
        "/uploads", json={"filename": "Le Petit Prince.pdf"}, headers=auth_header("tester-1")
    )
    assert created.status_code == 200, created.text
    upload_uri = created.json()["upload_uri"]
    fake_storage.write(upload_uri, b"%PDF-1.7 fake")

    submitted = client.post(
        "/requests",
        json={"upload_uri": upload_uri, "rights_declaration": {"text": "domaine public"}},
        headers=auth_header("tester-1"),
    )
    request_id = submitted.json()["id"]

    client.post(f"/requests/{request_id}/approve", json={}, headers=auth_header("root"))

    book = fake_state_store.list_books()[0]
    assert book.original_filename == "Le Petit Prince.pdf"
    assert book.slug.startswith("le-petit-prince-")
