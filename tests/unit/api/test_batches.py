"""Vérifie ROLE-04, ARCH-40, ARCH-06, SEQ-10, SEQ-13 : `POST /batches` crée un job par
document avec un `batch_id` commun et publie un `ingestion.requested` par job ;
`GET /batches` et `GET /batches/{id}` relisent les batchs de l'appelant et les documents
d'un batch ; `POST /batches/{id}/validate` valide plusieurs documents du batch en une
action.

Conventions retenues pour l'implémentation (routes non encore écrites) :
- `POST /batches` répond 201 avec `{"batch_id": str, "jobs": [{"job_id", "slug"}, …]}` ;
- `POST /batches/{id}/validate` répond 200 avec `{"validated": [slug, …]}`.

Formes retenues par T-060 pour les deux lectures de SEQ-13, que l'exigence ne normalise
pas (elle impose de pouvoir lister, pas la forme de chaque ligne) :

- `GET /batches` répond 200 avec une liste de `BatchSummary`
  `{batch_id: str, documents: int, awaiting_validation: int, created_at: str}`, triée du
  batch le plus récent au plus ancien. `documents` compte les jobs du batch (un par
  document, ARCH-42), `awaiting_validation` ceux dont le document attend sa validation
  (le décompte qui dit où aller sans ouvrir chaque batch, SEQ-10) et `created_at` est le
  `created_at` le plus ancien des jobs du batch, en isoformat ;
- `GET /batches/{id}` répond 200 avec un `BatchView`
  `{batch_id: str, documents: [{slug, original_filename, state, alerts}, …]}`, un
  `BatchDocument` par job du batch, dans l'ordre des slugs.

Un batch n'est pas une entité persistée : les deux lectures DOIVENT être dérivées des
jobs partageant le même `batch_id` (SEQ-13, §14.2).
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from delonghi.core.models import (
    Book,
    IngestionJob,
    JobStep,
    QualityAlert,
    SummaryPlan,
    Validation,
)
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


# --- SEQ-10, SEQ-12 : une validation groupée est une action, pas une suite d'écritures ---


def test_batch_validate_refuses_everything_when_one_document_is_not_awaiting(
    client: TestClient,
    fake_state_store: FakeStateStore,
    fake_clock: FakeClock,
    fake_event_publisher: FakeEventPublisher,
) -> None:
    """Vérifie SEQ-10, SEQ-12 : une validation groupée dont un document n'est pas
    `awaiting_validation` ne valide **aucun** document du batch et ne publie aucun
    événement.

    SEQ-10 demande de valider plusieurs documents « en une seule action » ; SEQ-12 fait
    refuser la transition pour un document dans un autre état
    (`INVALID_STATE_TRANSITION`). Les deux ensemble interdisent l'écriture partielle :
    une route qui écrirait les deux premiers slugs puis échouerait sur le troisième
    laisserait la séquence B lancée pour une partie du lot, sans que l'appel ait réussi
    et sans qu'aucune réponse dise lesquels. L'état des documents DOIT donc être vérifié
    avant la première écriture, comme leur appartenance au batch l'est déjà."""
    register_user(fake_state_store, "owner-1", Role.BATCH)
    _batch_awaiting_validation(fake_state_store, fake_clock, owner="owner-1")
    register_book(
        fake_state_store,
        "troisieme-33333333",
        "owner-1",
        state=DocumentState.COMPLETED,
        summary_plan=_plan(),
    )
    fake_state_store.save_job(
        IngestionJob(
            id="job-3",
            slug="troisieme-33333333",
            version=1,
            user_id="owner-1",
            mode=JobMode.BATCH,
            batch_id="batch-1",
            llm_schedule=LlmSchedule.OFF_PEAK,
            review_gate=ReviewGate.REQUIRED,
            status=StepStatus.DONE,
            sequence=Sequence.B,
            steps=[JobStep(step=step) for step in SEQUENCE_B],
            created_at=fake_clock.now(),
        )
    )

    response = client.post(
        "/batches/batch-1/validate",
        json={"slugs": ["premier-11111111", "second-22222222", "troisieme-33333333"]},
        headers=auth_header("owner-1"),
    )

    assert response.status_code == 400, response.text
    assert response.json()["error"]["code"] == "INVALID_STATE_TRANSITION"
    for slug in ("premier-11111111", "second-22222222"):
        book = fake_state_store.get_book(slug)
        assert book is not None
        assert book.state is DocumentState.AWAITING_VALIDATION, (
            f"{slug} was validated although the whole call was refused (SEQ-10)"
        )
        assert book.validation.validated_by is None
        assert book.validation.validated_at is None
    assert fake_state_store.get_book("troisieme-33333333") is not None
    assert fake_event_publisher.events == []


@pytest.mark.parametrize(
    "state",
    [DocumentState.AWAITING_VALIDATION, DocumentState.COMPLETED],
    ids=["awaiting", "already-validated"],
)
def test_batch_validate_of_another_users_document_is_not_found_whatever_its_state(
    client: TestClient,
    fake_state_store: FakeStateStore,
    fake_clock: FakeClock,
    fake_event_publisher: FakeEventPublisher,
    state: DocumentState,
) -> None:
    """Vérifie ROLE-13, SEQ-10 : un slug appartenant à un autre utilisateur répond 404,
    **quel que soit l'état** du document, et n'écrit rien.

    La réponse ne doit pas dépendre de l'état : si un document étranger en attente
    répondait 404 et un document étranger déjà validé 400 `INVALID_STATE_TRANSITION`, la
    différence renseignerait sur l'état d'un document d'autrui. La vérification d'état
    faite avant la première écriture (pour l'atomicité que SEQ-10 exige) doit donc passer
    par le même contrôle de propriété que l'écriture elle-même.
    """
    register_user(fake_state_store, "owner-1", Role.BATCH)
    register_user(fake_state_store, "intrus", Role.BATCH)
    _batch_awaiting_validation(fake_state_store, fake_clock, owner="owner-1")
    register_book(fake_state_store, "etranger-99999999", "owner-1", state=state)
    fake_state_store.save_job(
        IngestionJob(
            id="job-etranger",
            slug="etranger-99999999",
            version=1,
            user_id="owner-1",
            mode=JobMode.BATCH,
            batch_id="batch-1",
            llm_schedule=LlmSchedule.OFF_PEAK,
            review_gate=ReviewGate.REQUIRED,
            status=StepStatus.PENDING,
            sequence=Sequence.A,
            created_at=fake_clock.now(),
        )
    )

    response = client.post(
        "/batches/batch-1/validate",
        json={"slugs": ["etranger-99999999"]},
        headers=auth_header("intrus"),
    )

    assert response.status_code == 404, response.text
    assert response.json()["error"]["code"] == "DOCUMENT_NOT_FOUND"
    book = fake_state_store.get_book("etranger-99999999")
    assert book is not None
    assert book.state is state
    assert fake_event_publisher.events == []


# --- SEQ-13 : lecture des batchs -----------------------------------------------------


def _alert(code: str) -> QualityAlert:
    return QualityAlert(code=code, message=f"message de {code}")


def _register_batch(
    fake_state_store: FakeStateStore,
    *,
    batch_id: str,
    owner: str,
    documents: tuple[tuple[str, DocumentState, list[QualityAlert]], ...],
    created_at: datetime,
) -> None:
    """Un batch : un job par document (ARCH-42), tous porteurs du même `batch_id`.

    Rien d'autre n'est écrit : un batch n'est pas une entité persistée (SEQ-13), donc la
    situation de départ d'une lecture de batch est exactement celle-ci — des jobs et des
    documents, et aucun objet « batch ».
    """
    for index, (slug, state, alerts) in enumerate(documents, start=1):
        fake_state_store.save_book(
            Book(
                slug=slug,
                sha256="a" * 64,
                original_filename=f"{slug.rsplit('-', 1)[0]}.pdf",
                owner_id=owner,
                state=state,
                validation=Validation(alerts=alerts),
            )
        )
        fake_state_store.save_job(
            IngestionJob(
                id=f"{batch_id}-job-{index}",
                slug=slug,
                version=1,
                user_id=owner,
                mode=JobMode.BATCH,
                batch_id=batch_id,
                llm_schedule=LlmSchedule.OFF_PEAK,
                review_gate=ReviewGate.REQUIRED,
                status=StepStatus.PENDING,
                sequence=Sequence.A,
                steps=[JobStep(step=step) for step in SEQUENCE_B],
                # Le batch est daté par le plus ancien de ses jobs : les jobs d'un même
                # batch ne sont pas créés au même instant.
                created_at=created_at + index * ONE_MINUTE,
            )
        )


ONE_MINUTE = timedelta(minutes=1)
OLDER = datetime(2026, 2, 1, 9, 0, tzinfo=UTC)
NEWER = datetime(2026, 3, 1, 9, 0, tzinfo=UTC)


def _two_batches_of_one_owner(fake_state_store: FakeStateStore, owner: str) -> None:
    _register_batch(
        fake_state_store,
        batch_id="batch-older",
        owner=owner,
        documents=(
            ("premier-11111111", DocumentState.AWAITING_VALIDATION, [_alert("LOW_VERIFIED_RATIO")]),
            ("second-22222222", DocumentState.COMPLETED, []),
        ),
        created_at=OLDER,
    )
    _register_batch(
        fake_state_store,
        batch_id="batch-newer",
        owner=owner,
        documents=(("troisieme-33333333", DocumentState.ANALYSIS_RUNNING, []),),
        created_at=NEWER,
    )


def test_get_batches_lists_the_batches_of_the_caller(
    client: TestClient, fake_state_store: FakeStateStore
) -> None:
    """Vérifie SEQ-13, ROLE-13 : `GET /batches` liste les batchs de l'appelant, et
    seulement les siens — ceux d'un autre utilisateur n'apparaissent pas, pas même par
    leur identifiant. La liste est dérivée des jobs partageant un `batch_id`."""
    register_user(fake_state_store, "owner-1", Role.BATCH)
    register_user(fake_state_store, "owner-2", Role.BATCH)
    _two_batches_of_one_owner(fake_state_store, "owner-1")
    _register_batch(
        fake_state_store,
        batch_id="batch-ailleurs",
        owner="owner-2",
        documents=(("quatrieme-44444444", DocumentState.AWAITING_VALIDATION, []),),
        created_at=NEWER,
    )

    response = client.get("/batches", headers=auth_header("owner-1"))

    assert response.status_code == 200, response.text
    batches = response.json()
    assert [batch["batch_id"] for batch in batches] == ["batch-newer", "batch-older"], (
        "GET /batches lists the caller's batches, most recent first (SEQ-13)"
    )


def test_get_batches_counts_the_documents_and_those_awaiting_validation(
    client: TestClient, fake_state_store: FakeStateStore
) -> None:
    """Vérifie SEQ-13, SEQ-10 : chaque ligne porte le nombre de documents du batch et
    combien attendent leur validation.

    SEQ-10 fait attendre chaque document **individuellement** : sans ce décompte, il
    faudrait ouvrir chaque batch pour trouver celui qui attend quelque chose. Le batch
    le plus ancien compte deux documents dont un seul est `awaiting_validation`."""
    register_user(fake_state_store, "owner-1", Role.BATCH)
    _two_batches_of_one_owner(fake_state_store, "owner-1")

    response = client.get("/batches", headers=auth_header("owner-1"))

    assert response.status_code == 200, response.text
    by_id = {batch["batch_id"]: batch for batch in response.json()}
    assert by_id["batch-older"]["documents"] == 2
    assert by_id["batch-older"]["awaiting_validation"] == 1
    assert by_id["batch-newer"]["documents"] == 1
    assert by_id["batch-newer"]["awaiting_validation"] == 0


def test_get_batches_dates_a_batch_by_its_oldest_job(
    client: TestClient, fake_state_store: FakeStateStore
) -> None:
    """Vérifie SEQ-13 : un batch n'étant pas persisté, il n'a pas de date propre ; sa
    date est celle du plus ancien de ses jobs — l'instant où le lot a été lancé, et non
    celui où son dernier job a été créé."""
    register_user(fake_state_store, "owner-1", Role.BATCH)
    _two_batches_of_one_owner(fake_state_store, "owner-1")

    response = client.get("/batches", headers=auth_header("owner-1"))

    by_id = {batch["batch_id"]: batch for batch in response.json()}
    assert datetime.fromisoformat(by_id["batch-older"]["created_at"]) == OLDER + ONE_MINUTE
    assert datetime.fromisoformat(by_id["batch-newer"]["created_at"]) == NEWER + ONE_MINUTE


def test_get_batches_ignores_jobs_without_a_batch(
    client: TestClient, fake_state_store: FakeStateStore
) -> None:
    """Vérifie SEQ-13 : la liste est dérivée des jobs qui portent un `batch_id`. Un job
    One Shot n'a pas de `batch_id` (`IngestionJob.batch_id` vaut `None`) et ne doit donc
    former aucun batch, pas même un batch anonyme d'un document."""
    register_user(fake_state_store, "owner-1", Role.BATCH)
    register_book(fake_state_store, "oneshot-55555555", "owner-1")
    fake_state_store.save_job(
        IngestionJob(
            id="job-oneshot",
            slug="oneshot-55555555",
            version=1,
            user_id="owner-1",
            mode=JobMode.ONESHOT,
            llm_schedule=LlmSchedule.NOW,
            review_gate=ReviewGate.REQUIRED,
            status=StepStatus.PENDING,
            sequence=Sequence.A,
            created_at=NEWER,
        )
    )

    response = client.get("/batches", headers=auth_header("owner-1"))

    assert response.status_code == 200, response.text
    assert response.json() == []


def test_get_batches_lists_every_batch_for_an_admin(
    client: TestClient, fake_state_store: FakeStateStore
) -> None:
    """Vérifie SEQ-13, ROLE-13 : un `admin` voit tous les batchs, y compris ceux qu'il
    n'a pas lancés — c'est la seule exception que ROLE-13 prévoit."""
    register_user(fake_state_store, "root", Role.ADMIN)
    _two_batches_of_one_owner(fake_state_store, "owner-1")
    _register_batch(
        fake_state_store,
        batch_id="batch-ailleurs",
        owner="owner-2",
        documents=(("quatrieme-44444444", DocumentState.AWAITING_VALIDATION, []),),
        created_at=NEWER,
    )

    response = client.get("/batches", headers=auth_header("root"))

    assert response.status_code == 200, response.text
    assert {batch["batch_id"] for batch in response.json()} == {
        "batch-older",
        "batch-newer",
        "batch-ailleurs",
    }


def test_get_batch_returns_its_documents_with_their_state_and_alerts(
    client: TestClient, fake_state_store: FakeStateStore
) -> None:
    """Vérifie SEQ-13, SEQ-09 : `GET /batches/{id}` renvoie les documents du batch avec
    leur état (§5.3) et leurs alertes de qualité (`Book.validation.alerts`,
    `QualityAlert{code, message}`).

    Ce sont les deux données dont la revue groupée a besoin : l'état dit lequel attend sa
    validation, les alertes disent ce que l'humain doit avoir lu avant de valider
    (SEQ-10). Le nom d'origine du fichier est joint, un slug n'étant pas lisible."""
    register_user(fake_state_store, "owner-1", Role.BATCH)
    _two_batches_of_one_owner(fake_state_store, "owner-1")

    response = client.get("/batches/batch-older", headers=auth_header("owner-1"))

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["batch_id"] == "batch-older"
    documents = {document["slug"]: document for document in body["documents"]}
    assert set(documents) == {"premier-11111111", "second-22222222"}
    assert documents["premier-11111111"]["state"] == "awaiting_validation"
    assert documents["premier-11111111"]["original_filename"] == "premier.pdf"
    assert documents["premier-11111111"]["alerts"] == [
        {"code": "LOW_VERIFIED_RATIO", "message": "message de LOW_VERIFIED_RATIO"}
    ]
    assert documents["second-22222222"]["state"] == "completed"
    assert documents["second-22222222"]["alerts"] == []


def test_a_batch_of_another_user_and_an_unknown_batch_answer_the_same_thing(
    client: TestClient, fake_state_store: FakeStateStore
) -> None:
    """Vérifie ROLE-13, SEQ-13 : le batch d'un autre utilisateur et un batch inexistant
    renvoient la **même** réponse — même statut, même code, même message.

    Un 403 révélerait que ce `batch_id` existe ; mais deux 404 **distincts** le
    révéleraient tout autant. C'est pourquoi les deux réponses sont comparées entre
    elles, et non chacune à un ensemble de codes acceptables : une implémentation
    répondant `BATCH_NOT_FOUND` pour l'un et `DOCUMENT_NOT_FOUND` pour l'autre
    satisferait deux assertions séparées tout en restant parfaitement discernable.
    """
    register_user(fake_state_store, "caller", Role.BATCH)
    register_user(fake_state_store, "owner-2", Role.BATCH)
    _register_batch(
        fake_state_store,
        batch_id="batch-ailleurs",
        owner="owner-2",
        documents=(("quatrieme-44444444", DocumentState.AWAITING_VALIDATION, []),),
        created_at=NEWER,
    )

    foreign = client.get("/batches/batch-ailleurs", headers=auth_header("caller"))
    unknown = client.get("/batches/batch-inconnu", headers=auth_header("caller"))

    assert foreign.status_code == 404, foreign.text
    assert unknown.status_code == foreign.status_code
    # Le refus vient de la route, pas de l'absence de route : il porte un code (API-05).
    assert "error" in foreign.json(), foreign.text
    assert foreign.json()["error"]["code"] == unknown.json()["error"]["code"]
    # Seul l'identifiant demandé diffère : le message ne dit rien de plus sur l'un que
    # sur l'autre.
    assert foreign.json()["error"]["message"].replace("batch-ailleurs", "X") == unknown.json()[
        "error"
    ]["message"].replace("batch-inconnu", "X")


@pytest.mark.parametrize(
    "role,expected",
    [
        (Role.VIEWER, 403),
        (Role.TESTER, 403),
        (Role.ONESHOT, 403),
        (Role.BATCH, 200),
        (Role.ADMIN, 200),
    ],
)
def test_the_batch_read_routes_require_the_batch_role(
    client: TestClient, fake_state_store: FakeStateStore, role: Role, expected: int
) -> None:
    """Vérifie SEQ-13, ROLE-04, ROLE-10, API-03 : les deux lectures sont réservées au
    rôle `batch` et au-delà, comme les deux écritures du §12 — les rôles sont cumulatifs
    dans l'ordre `viewer < tester < oneshot < batch < admin`."""
    register_user(fake_state_store, "caller", role)
    _two_batches_of_one_owner(fake_state_store, "caller")

    assert client.get("/batches", headers=auth_header("caller")).status_code == expected
    assert client.get("/batches/batch-older", headers=auth_header("caller")).status_code == expected


def test_the_batch_read_routes_do_not_run_any_step(
    client: TestClient, fake_state_store: FakeStateStore
) -> None:
    """Vérifie SEQ-13, ARCH-06 : les deux lectures sont des lectures — elles n'exécutent
    aucune étape et ne modifient ni les jobs ni les documents du batch."""
    register_user(fake_state_store, "owner-1", Role.BATCH)
    _two_batches_of_one_owner(fake_state_store, "owner-1")
    before = (fake_state_store.list_books(), fake_state_store.list_jobs())

    assert client.get("/batches", headers=auth_header("owner-1")).status_code == 200
    assert client.get("/batches/batch-older", headers=auth_header("owner-1")).status_code == 200

    assert (fake_state_store.list_books(), fake_state_store.list_jobs()) == before


def test_the_book_model_carries_no_batch_id(app: FastAPI) -> None:
    """Vérifie SEQ-13 : aucun champ `batch_id` n'est ajouté au modèle `Book`. Le
    `batch_id` appartient au job (`IngestionJob.batch_id`, §14.2) et la liste d'un batch
    DOIT être dérivée des jobs : le porter aussi sur le document ferait deux sources de
    vérité pour la même donnée, qu'une relance en nouvelle version (NAM-12) suffirait à
    désaccorder. Le contrôle porte sur le modèle **et** sur le schéma OpenAPI publié, que
    le client du front est généré depuis (API-04)."""
    assert "batch_id" not in Book.model_fields, (
        "Book must not carry batch_id: it belongs to IngestionJob (SEQ-13)"
    )
    schemas = app.openapi()["components"]["schemas"]
    assert "batch_id" not in schemas["Book"]["properties"]
    assert "batch_id" in schemas["IngestionJob"]["properties"], (
        "sanity check: batch_id is a field of IngestionJob (§14.2)"
    )
