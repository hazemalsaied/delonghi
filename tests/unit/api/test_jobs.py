"""Vérifie ARCH-40, ARCH-06, ROLE-03, ROLE-13, SCH-08, NAM-07 : `POST /jobs`
crée le document et le job, publie `ingestion.requested` et répond sans exécuter
la moindre étape ; `GET /jobs/{id}` renvoie l'état du job ; `POST
/jobs/{id}/run-now` déplace les étapes planifiées à maintenant sans les exécuter.

Conventions retenues pour l'implémentation (routes non encore écrites) :
- `POST /jobs` répond 201 avec `{"job_id": str, "slug": str, "state": str}` ;
- `POST /jobs/{id}/run-now` répond 200 ;
- le slug vient de `make_slug(filename=original_filename, sha256=sha256(octets lus
  depuis `deps.storage.read(upload_uri)`), xmp_title=…)`, le titre XMP étant lu via
  le port `PdfReader` pour que le slug soit identique à celui de P0 (NAM-02).
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from delonghi.core import paths
from delonghi.core.config import load_config
from delonghi.core.container import build_ports
from delonghi.core.models import AdminDefaults, IngestionJob, JobStep
from delonghi.core.models.enums import (
    DocumentState,
    JobMode,
    LlmSchedule,
    ReviewGate,
    Role,
    Sequence,
    StepStatus,
)
from delonghi.core.naming import make_slug
from delonghi.core.orchestrator import Orchestrator
from delonghi.core.sequences import SequenceRunner
from delonghi.core.steps import SEQUENCE_A, SEQUENCE_B, StepContext, StepResult
from tests.fakes import (
    FakeClock,
    FakeEventPublisher,
    FakePdf,
    FakePdfReader,
    FakeStateStore,
    fake_registry,
)
from tests.unit.api.conftest import (
    FakeSignedStorage,
    auth_header,
    expected_slug,
    register_book,
    register_user,
    upload,
)

RUNNING_OR_FINISHED = {StepStatus.RUNNING, StepStatus.DONE, StepStatus.FAILED}

XMP_LES_MISERABLES = (
    '<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
    '<rdf:Description xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title><rdf:Alt>'
    '<rdf:li xml:lang="x-default">Les Misérables</rdf:li>'
    "</rdf:Alt></dc:title></rdf:Description></rdf:RDF></x:xmpmeta>"
)
"""Paquet XMP de la même forme que celui des tests de P0 (`tests/unit/steps/test_p0_ingest.py`)."""


def _post_job(
    client: TestClient, storage: FakeSignedStorage, uid: str, *, filename: str = "Mon Livre.pdf"
):  # type: ignore[no-untyped-def]
    uri = upload(storage, name="u1.pdf")
    return client.post(
        "/jobs",
        json={"upload_uri": uri, "original_filename": filename},
        headers=auth_header(uid),
    )


def test_post_jobs_creates_a_book_and_a_job(
    client: TestClient,
    fake_state_store: FakeStateStore,
    fake_storage: FakeSignedStorage,
) -> None:
    """Vérifie ARCH-40, NAM-01 : `POST /jobs` crée un `Book` à l'état `analysis_pending` au slug calculé et un `IngestionJob` `pending` en séquence A."""
    register_user(fake_state_store, "owner-1", Role.ONESHOT)

    response = _post_job(client, fake_storage, "owner-1")

    assert response.status_code == 201, response.text
    body = response.json()
    slug = expected_slug("Mon Livre.pdf")
    assert body["slug"] == slug

    book = fake_state_store.get_book(slug)
    assert book is not None
    assert book.owner_id == "owner-1"
    assert book.state is DocumentState.ANALYSIS_PENDING
    assert book.original_filename == "Mon Livre.pdf"

    job = fake_state_store.get_job(body["job_id"])
    assert job is not None
    assert job.slug == slug
    assert job.user_id == "owner-1"
    assert job.mode is JobMode.ONESHOT
    assert job.status is StepStatus.PENDING
    assert job.sequence is Sequence.A


def test_post_jobs_plans_both_sequences(
    client: TestClient, fake_state_store: FakeStateStore, fake_storage: FakeSignedStorage
) -> None:
    """Vérifie ARCH-40 : le job créé porte les étapes des séquences A et B, toutes en attente."""
    register_user(fake_state_store, "owner-1", Role.ONESHOT)

    response = _post_job(client, fake_storage, "owner-1")

    job = fake_state_store.get_job(response.json()["job_id"])
    assert job is not None
    assert [entry.step for entry in job.steps] == list(SEQUENCE_A) + list(SEQUENCE_B)
    assert all(entry.status is StepStatus.PENDING for entry in job.steps)


def test_post_jobs_publishes_ingestion_requested(
    client: TestClient,
    fake_state_store: FakeStateStore,
    fake_storage: FakeSignedStorage,
    fake_event_publisher: FakeEventPublisher,
    fake_clock: FakeClock,
) -> None:
    """Vérifie ARCH-40, EVT-01 : la route publie `ingestion.requested` avec `job_id` dans le payload et l'enveloppe horodatée par l'horloge."""
    register_user(fake_state_store, "owner-1", Role.ONESHOT)

    response = _post_job(client, fake_storage, "owner-1")

    assert [event.event for event in fake_event_publisher.events] == ["ingestion.requested"]
    event = fake_event_publisher.events[0]
    assert event.slug == response.json()["slug"]
    assert event.version == 1
    assert event.timestamp == fake_clock.now()
    assert event.payload["job_id"] == response.json()["job_id"]


def test_post_jobs_does_not_run_any_step(
    client: TestClient, fake_state_store: FakeStateStore, fake_storage: FakeSignedStorage
) -> None:
    """Vérifie ARCH-06, ARCH-40 : aucune étape n'est exécutée dans le cycle de la requête (aucun `started_at`, aucun artefact)."""
    register_user(fake_state_store, "owner-1", Role.ONESHOT)

    response = _post_job(client, fake_storage, "owner-1")

    job = fake_state_store.get_job(response.json()["job_id"])
    assert job is not None
    assert all(entry.started_at is None for entry in job.steps)
    assert all(entry.status not in RUNNING_OR_FINISHED for entry in job.steps)
    assert all(entry.artifact_uris == [] for entry in job.steps)


def test_post_jobs_keeps_the_requested_schedule_and_gate(
    client: TestClient, fake_state_store: FakeStateStore, fake_storage: FakeSignedStorage
) -> None:
    """Vérifie ARCH-40, SEQ-08 : `llm_schedule` et `review_gate` du corps sont enregistrés sur le job."""
    register_user(fake_state_store, "owner-1", Role.ONESHOT)
    uri = upload(fake_storage, name="u1.pdf")

    response = client.post(
        "/jobs",
        json={
            "upload_uri": uri,
            "original_filename": "livre.pdf",
            "llm_schedule": "off_peak",
            "review_gate": "auto",
        },
        headers=auth_header("owner-1"),
    )

    assert response.status_code == 201, response.text
    job = fake_state_store.get_job(response.json()["job_id"])
    assert job is not None
    assert job.llm_schedule is LlmSchedule.OFF_PEAK
    assert job.review_gate is ReviewGate.AUTO


@pytest.mark.parametrize(
    "role,expected",
    [(Role.TESTER, 403), (Role.ONESHOT, 201), (Role.BATCH, 201), (Role.ADMIN, 201)],
)
def test_post_jobs_requires_oneshot(
    client: TestClient,
    fake_state_store: FakeStateStore,
    fake_storage: FakeSignedStorage,
    role: Role,
    expected: int,
) -> None:
    """Vérifie ROLE-03, API-03 : seuls les rôles `oneshot` et au-delà peuvent lancer une ingestion One Shot."""
    register_user(fake_state_store, "caller", role)

    response = _post_job(client, fake_storage, "caller")

    assert response.status_code == expected, response.text


def test_post_jobs_refuses_a_duplicate_document(
    client: TestClient,
    fake_state_store: FakeStateStore,
    fake_storage: FakeSignedStorage,
    fake_event_publisher: FakeEventPublisher,
) -> None:
    """Vérifie NAM-07, API-05 : un second `POST /jobs` du même utilisateur sur le même fichier est refusé avec 409 et le code `DUPLICATE_DOCUMENT`."""
    register_user(fake_state_store, "owner-1", Role.ONESHOT)
    assert _post_job(client, fake_storage, "owner-1").status_code == 201

    response = _post_job(client, fake_storage, "owner-1")

    assert response.status_code == 409, response.text
    assert response.json()["error"]["code"] == "DUPLICATE_DOCUMENT"
    assert len(fake_state_store.list_jobs()) == 1
    assert len(fake_event_publisher.events) == 1


def _job_with_scheduled_steps(
    fake_state_store: FakeStateStore, fake_clock: FakeClock, *, owner: str
) -> IngestionJob:
    later = fake_clock.now() + timedelta(hours=9)
    job = IngestionJob(
        id="job-1",
        slug="livre-11111111",
        version=1,
        user_id=owner,
        mode=JobMode.BATCH,
        llm_schedule=LlmSchedule.OFF_PEAK,
        review_gate=ReviewGate.REQUIRED,
        status=StepStatus.SCHEDULED,
        sequence=Sequence.B,
        steps=[
            JobStep(step="P9", status=StepStatus.SCHEDULED, scheduled_for=later),
            JobStep(step="P10", status=StepStatus.SCHEDULED, scheduled_for=later),
            JobStep(step="P12", status=StepStatus.PENDING),
        ],
        created_at=fake_clock.now(),
    )
    fake_state_store.save_job(job)
    return job


def test_get_job_returns_its_status_and_steps(
    client: TestClient, fake_state_store: FakeStateStore, fake_clock: FakeClock
) -> None:
    """Vérifie API-03 : `GET /jobs/{id}` renvoie le statut du job et celui de chacune de ses étapes."""
    register_user(fake_state_store, "owner-1")
    _job_with_scheduled_steps(fake_state_store, fake_clock, owner="owner-1")

    response = client.get("/jobs/job-1", headers=auth_header("owner-1"))

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["id"] == "job-1"
    assert body["status"] == "scheduled"
    assert {entry["step"]: entry["status"] for entry in body["steps"]} == {
        "P9": "scheduled",
        "P10": "scheduled",
        "P12": "pending",
    }


def test_get_job_of_another_user_is_not_found(
    client: TestClient, fake_state_store: FakeStateStore, fake_clock: FakeClock
) -> None:
    """Vérifie ROLE-13 : le job d'un autre utilisateur est introuvable (404) pour un non-admin."""
    register_user(fake_state_store, "owner-1")
    register_user(fake_state_store, "owner-2")
    _job_with_scheduled_steps(fake_state_store, fake_clock, owner="owner-2")

    response = client.get("/jobs/job-1", headers=auth_header("owner-1"))

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "JOB_NOT_FOUND"


def test_get_job_is_visible_to_an_admin(
    client: TestClient, fake_state_store: FakeStateStore, fake_clock: FakeClock
) -> None:
    """Vérifie ROLE-13 : un `admin` consulte le job d'un autre utilisateur."""
    register_user(fake_state_store, "owner-2")
    register_user(fake_state_store, "root", Role.ADMIN)
    _job_with_scheduled_steps(fake_state_store, fake_clock, owner="owner-2")

    response = client.get("/jobs/job-1", headers=auth_header("root"))

    assert response.status_code == 200


def test_get_unknown_job_is_not_found(client: TestClient, fake_state_store: FakeStateStore) -> None:
    """Vérifie API-05 : un identifiant de job inconnu renvoie 404 avec le code `JOB_NOT_FOUND`."""
    register_user(fake_state_store, "owner-1")

    response = client.get("/jobs/nope", headers=auth_header("owner-1"))

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "JOB_NOT_FOUND"


def test_run_now_reschedules_scheduled_steps_to_now(
    client: TestClient, fake_state_store: FakeStateStore, fake_clock: FakeClock
) -> None:
    """Vérifie SCH-08 : `POST /jobs/{id}/run-now` ramène le `scheduled_for` des étapes `scheduled` à maintenant, sans toucher aux autres."""
    register_user(fake_state_store, "owner-1", Role.BATCH)
    _job_with_scheduled_steps(fake_state_store, fake_clock, owner="owner-1")

    response = client.post("/jobs/job-1/run-now", headers=auth_header("owner-1"))

    assert response.status_code == 200, response.text
    job = fake_state_store.get_job("job-1")
    assert job is not None
    by_step = {entry.step: entry for entry in job.steps}
    assert by_step["P9"].scheduled_for == fake_clock.now()
    assert by_step["P10"].scheduled_for == fake_clock.now()
    assert by_step["P9"].status is StepStatus.SCHEDULED
    assert by_step["P12"].scheduled_for is None
    assert by_step["P12"].status is StepStatus.PENDING


def test_run_now_does_not_run_any_step(
    client: TestClient, fake_state_store: FakeStateStore, fake_clock: FakeClock
) -> None:
    """Vérifie ARCH-06 : `run-now` n'exécute aucune étape dans le cycle de la requête (aucun `started_at`, aucun statut terminal)."""
    register_user(fake_state_store, "owner-1", Role.BATCH)
    _job_with_scheduled_steps(fake_state_store, fake_clock, owner="owner-1")

    response = client.post("/jobs/job-1/run-now", headers=auth_header("owner-1"))

    assert response.status_code == 200, response.text
    job = fake_state_store.get_job("job-1")
    assert job is not None
    assert all(entry.started_at is None for entry in job.steps)
    assert all(entry.status not in RUNNING_OR_FINISHED for entry in job.steps)


@pytest.mark.parametrize(
    "role,expected",
    [(Role.TESTER, 403), (Role.ONESHOT, 403), (Role.BATCH, 200), (Role.ADMIN, 200)],
)
def test_run_now_requires_batch(
    client: TestClient,
    fake_state_store: FakeStateStore,
    fake_clock: FakeClock,
    role: Role,
    expected: int,
) -> None:
    """Vérifie SCH-08, API-03 : seuls les rôles `batch` et au-delà peuvent forcer l'exécution immédiate d'un job planifié."""
    register_user(fake_state_store, "caller", role)
    _job_with_scheduled_steps(fake_state_store, fake_clock, owner="caller")

    response = client.post("/jobs/job-1/run-now", headers=auth_header("caller"))

    assert response.status_code == expected, response.text


def test_run_now_on_another_users_job_is_not_found(
    client: TestClient, fake_state_store: FakeStateStore, fake_clock: FakeClock
) -> None:
    """Vérifie ROLE-13 : un utilisateur `batch` ne peut pas relancer le job d'un autre utilisateur (404)."""
    register_user(fake_state_store, "caller", Role.BATCH)
    register_user(fake_state_store, "owner-2")
    _job_with_scheduled_steps(fake_state_store, fake_clock, owner="owner-2")

    response = client.post("/jobs/job-1/run-now", headers=auth_header("caller"))

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "JOB_NOT_FOUND"


def test_post_jobs_stores_the_source_pdf_for_the_worker(
    client: TestClient, fake_state_store: FakeStateStore, fake_storage: FakeSignedStorage
) -> None:
    """Vérifie ARCH-40, P0-02 : les octets téléversés sont écrits sous `runs/{slug}/source.pdf`,
    seul endroit où P0 et les étapes suivantes les lisent ; sans cela le worker échouerait."""
    register_user(fake_state_store, "owner-1", Role.ONESHOT)
    uri = upload(fake_storage, name="u1.pdf", data=b"%PDF-1.7 contenu")

    response = client.post(
        "/jobs",
        json={"upload_uri": uri, "original_filename": "livre.pdf"},
        headers=auth_header("owner-1"),
    )

    slug = response.json()["slug"]
    assert fake_storage.read(paths.source_pdf(slug)) == b"%PDF-1.7 contenu"


def test_post_jobs_defaults_the_schedule_to_now_for_one_shot(
    client: TestClient, fake_state_store: FakeStateStore, fake_storage: FakeSignedStorage
) -> None:
    """Vérifie SCH-07 : sans `llm_schedule` explicite, un job One Shot est planifié `now`."""
    register_user(fake_state_store, "owner-1", Role.ONESHOT)

    response = _post_job(client, fake_storage, "owner-1")

    job = fake_state_store.get_job(response.json()["job_id"])
    assert job is not None
    assert job.llm_schedule is LlmSchedule.NOW


def test_post_jobs_records_the_resolved_configuration(
    client: TestClient, fake_state_store: FakeStateStore, fake_storage: FakeSignedStorage
) -> None:
    """Vérifie DATA-13, CFG-02 : le job porte la configuration résolue complète, pas un dictionnaire vide."""
    register_user(fake_state_store, "owner-1", Role.ONESHOT)

    response = _post_job(client, fake_storage, "owner-1")

    job = fake_state_store.get_job(response.json()["job_id"])
    assert job is not None
    assert job.config["version"] == 1
    assert job.config["steps"]["chunk"]["max_tokens"] == 512  # type: ignore[index]


def test_post_jobs_applies_the_admin_defaults(
    client: TestClient, fake_state_store: FakeStateStore, fake_storage: FakeSignedStorage
) -> None:
    """Vérifie DATA-13 : la configuration par défaut écrite par l'admin est appliquée au job créé."""
    register_user(fake_state_store, "owner-1", Role.ONESHOT)
    fake_state_store.save_admin_defaults(
        AdminDefaults(config={"steps": {"chunk": {"max_tokens": 256}}})
    )

    response = _post_job(client, fake_storage, "owner-1")

    job = fake_state_store.get_job(response.json()["job_id"])
    assert job is not None
    assert job.config["steps"]["chunk"]["max_tokens"] == 256  # type: ignore[index]


def test_post_jobs_applies_a_preset_over_the_admin_defaults(
    client: TestClient, fake_state_store: FakeStateStore, fake_storage: FakeSignedStorage
) -> None:
    """Vérifie DATA-13, CFG-05 : la précédence complète référence < `AdminDefaults` < preset
    < requête, chaque maillon étant vérifié sur une clé que la couche suivante surcharge
    réellement : `export.formats` oppose `AdminDefaults` au preset `fast`, `chunk.max_tokens`
    oppose la requête à `AdminDefaults`."""
    register_user(fake_state_store, "owner-1", Role.ONESHOT)
    fake_state_store.save_admin_defaults(
        AdminDefaults(
            config={
                "steps": {
                    "export": {"formats": ["markdown"]},
                    "chunk": {"max_tokens": 256},
                }
            }
        )
    )
    uri = upload(fake_storage, name="u1.pdf")

    response = client.post(
        "/jobs",
        json={
            "upload_uri": uri,
            "original_filename": "livre.pdf",
            "preset": "fast",
            "config": {"steps": {"chunk": {"max_tokens": 128}}},
        },
        headers=auth_header("owner-1"),
    )

    assert response.status_code == 201, response.text
    job = fake_state_store.get_job(response.json()["job_id"])
    assert job is not None
    steps = job.config["steps"]
    # Le preset `fast` bat `AdminDefaults` (qui demandait `["markdown"]`)...
    assert steps["export"]["formats"] == ["json", "jsonl"]  # type: ignore[index]
    # ...et la requête bat `AdminDefaults` (qui demandait 256).
    assert steps["chunk"]["max_tokens"] == 128  # type: ignore[index]


def test_post_jobs_refuses_an_upload_above_the_limit(
    client: TestClient, fake_state_store: FakeStateStore, fake_storage: FakeSignedStorage
) -> None:
    """Vérifie NFR-22 : un téléversement au-delà de `limits.max_upload_mb` est refusé par l'API,
    sans attendre que le worker échoue."""
    register_user(fake_state_store, "owner-1", Role.ONESHOT)
    fake_state_store.save_admin_defaults(AdminDefaults(config={"limits": {"max_upload_mb": 1}}))
    uri = upload(fake_storage, name="gros.pdf", data=b"x" * (2 * 1024 * 1024))

    response = client.post(
        "/jobs",
        json={"upload_uri": uri, "original_filename": "gros.pdf"},
        headers=auth_header("owner-1"),
    )

    assert response.status_code == 400, response.text
    assert response.json()["error"]["code"] == "PDF_TOO_LARGE"
    assert fake_state_store.list_jobs() == []


## --- §12 « Statut d'un job et de ses étapes » : SEQ-14 et SEQ-15 (T-056) ----------------------
#
# SEQ-14 énonce la dérivation du statut du job à partir de celui de ses étapes, SEQ-15 que la
# valeur enregistrée n'en est qu'un cache. Avant la v1.19.0 de SPEC.md, aucune exigence ne portait
# sur le statut au niveau du *job* et ces docstrings citaient `SEQ-12` par analogie, alors que
# SEQ-12 régit l'état du *document* (`Book.state`) ; voir ADR-034.


@dataclass
class Recorder:
    """Étape factice, à l'image de celle de `tests/unit/test_sequences.py`."""

    id: str
    name: str
    depends_on: tuple[str, ...]
    log: list[str]
    fail: bool = False

    def run(self, ctx: StepContext) -> StepResult:
        self.log.append(self.id)
        if self.fail:
            raise RuntimeError(f"{self.id} failed")
        return StepResult()


def _runner(
    store: FakeStateStore,
    storage: FakeSignedStorage,
    clock: FakeClock,
    *,
    failing: str | None = None,
) -> SequenceRunner:
    """Un `SequenceRunner` câblé sur les **mêmes** faux que l'API (QA-06).

    L'API ne doit jamais exécuter une étape (ARCH-06) : pour éprouver `GET /jobs/{id}` sur un
    job qui a réellement progressé, on fait avancer les étapes hors de la requête, comme le
    worker, puis on interroge la route.
    """
    config = load_config()
    registry = fake_registry()
    for name in ("sqlite", "firestore"):
        registry.register("state_store", name, lambda ctx: store)
    for name in ("local", "gcs"):
        registry.register("storage", name, lambda ctx: storage)
    registry.register("clock", "system", lambda ctx: clock)
    ports = build_ports(config, registry)
    steps = [
        Recorder(s, s.lower(), (), [], fail=(s == failing))
        for s in list(SEQUENCE_A) + list(SEQUENCE_B)
    ]
    return SequenceRunner(Orchestrator(ports=ports, config=config, steps=steps))


def _created_job(
    client: TestClient, fake_state_store: FakeStateStore, fake_storage: FakeSignedStorage
) -> str:
    register_user(fake_state_store, "owner-1", Role.ONESHOT)
    response = _post_job(client, fake_storage, "owner-1")
    assert response.status_code == 201, response.text
    job_id: str = response.json()["job_id"]
    return job_id


def test_get_job_status_reports_a_started_sequence_as_running(
    client: TestClient,
    fake_state_store: FakeStateStore,
    fake_storage: FakeSignedStorage,
    fake_clock: FakeClock,
) -> None:
    """Vérifie SEQ-14 et le §12 : après
    l'exécution des premières étapes de A, `GET /jobs/{id}` annonce `running` et non `pending`."""
    job_id = _created_job(client, fake_state_store, fake_storage)
    runner = _runner(fake_state_store, fake_storage, fake_clock)

    runner.orchestrator.run_steps(job_id, ["P0", "P1", "P2"])

    body = client.get(f"/jobs/{job_id}", headers=auth_header("owner-1")).json()
    assert {entry["step"]: entry["status"] for entry in body["steps"]}["P0"] == "done"
    assert body["status"] == "running"


def test_get_job_status_is_coherent_with_the_status_of_its_steps(
    client: TestClient,
    fake_state_store: FakeStateStore,
    fake_storage: FakeSignedStorage,
    fake_clock: FakeClock,
) -> None:
    """Vérifie SEQ-14 et le §12 : une fois les
    deux séquences exécutées, `GET /jobs/{id}` annonce `done`, et toutes les étapes rendues
    sont `done` — le statut du job est bien la synthèse de celui de ses étapes."""
    job_id = _created_job(client, fake_state_store, fake_storage)
    runner = _runner(fake_state_store, fake_storage, fake_clock)
    runner.run_analysis(job_id)
    runner.validate(job_id, by="owner-1")

    body = client.get(f"/jobs/{job_id}", headers=auth_header("owner-1")).json()

    assert {entry["status"] for entry in body["steps"]} == {"done"}
    assert body["status"] == "done"


def test_get_job_status_reports_a_failed_step_as_failed(
    client: TestClient,
    fake_state_store: FakeStateStore,
    fake_storage: FakeSignedStorage,
    fake_clock: FakeClock,
) -> None:
    """Vérifie SEQ-14 et le §12 : l'échec d'une
    étape se lit sur le statut du job rendu par `GET /jobs/{id}`."""
    job_id = _created_job(client, fake_state_store, fake_storage)
    runner = _runner(fake_state_store, fake_storage, fake_clock, failing="P5")

    runner.run_analysis(job_id)

    body = client.get(f"/jobs/{job_id}", headers=auth_header("owner-1")).json()
    assert {entry["step"]: entry["status"] for entry in body["steps"]}["P5"] == "failed"
    assert body["status"] == "failed"


def test_get_job_status_ignores_a_stale_stored_status(
    client: TestClient,
    fake_state_store: FakeStateStore,
    fake_storage: FakeSignedStorage,
    fake_clock: FakeClock,
) -> None:
    """Vérifie SEQ-15 et le §12 : c'est la valeur **dérivée** des étapes qui est rendue, de
    sorte qu'une valeur enregistrée périmée — ici remise à `pending` dans le dépôt — ne puisse
    jamais être servie."""
    job_id = _created_job(client, fake_state_store, fake_storage)
    runner = _runner(fake_state_store, fake_storage, fake_clock)
    runner.run_analysis(job_id)
    stale = fake_state_store.get_job(job_id)
    assert stale is not None
    # Écriture directe dans le dépôt, sans passer par `save_job` : on simule une valeur
    # stockée devenue fausse (écrite par une version antérieure du code, ou par un autre
    # écrivain). La route ne doit pas la croire.
    fake_state_store.jobs[job_id] = stale.model_copy(update={"status": StepStatus.PENDING})

    body = client.get(f"/jobs/{job_id}", headers=auth_header("owner-1")).json()

    assert body["status"] == "done"


def test_get_job_status_does_not_contradict_the_document_state(
    client: TestClient,
    fake_state_store: FakeStateStore,
    fake_storage: FakeSignedStorage,
    fake_clock: FakeClock,
) -> None:
    """Vérifie SEQ-14, SEQ-12 et le §12 : un document `completed` n'a pas un job `pending`
    (SEQ-14 régit le statut du job, SEQ-12 l'état du document)."""
    job_id = _created_job(client, fake_state_store, fake_storage)
    runner = _runner(fake_state_store, fake_storage, fake_clock)
    runner.run_analysis(job_id)
    runner.validate(job_id, by="owner-1")
    book = fake_state_store.get_book(expected_slug("Mon Livre.pdf"))
    assert book is not None and book.state is DocumentState.COMPLETED

    body = client.get(f"/jobs/{job_id}", headers=auth_header("owner-1")).json()

    assert body["status"] not in {"pending", "failed"}


def test_post_jobs_names_the_document_from_the_xmp_title_like_p0(
    client: TestClient,
    fake_state_store: FakeStateStore,
    fake_storage: FakeSignedStorage,
    fake_pdf_reader: FakePdfReader,
) -> None:
    """Vérifie NAM-01, NAM-02 : quand le PDF porte un titre XMP exploitable, le slug calculé
    par l'API en dérive — comme `p0_ingest.ingest_pdf` — et non du nom de fichier."""
    register_user(fake_state_store, "owner-1", Role.ONESHOT)
    fake_pdf_reader.pdf = FakePdf(xmp_packet=XMP_LES_MISERABLES)
    uri = upload(fake_storage, name="u1.pdf", data=b"%PDF-1.7 fake")

    response = client.post(
        "/jobs",
        json={"upload_uri": uri, "original_filename": "scan-0042.pdf"},
        headers=auth_header("owner-1"),
    )

    assert response.status_code == 201, response.text
    slug = response.json()["slug"]
    assert slug.startswith("les-miserables-"), slug
    # Le même fichier enregistré par la CLI produit exactement ce slug.
    assert slug == make_slug(
        filename="scan-0042.pdf",
        sha256=hashlib.sha256(b"%PDF-1.7 fake").hexdigest(),
        xmp_title="Les Misérables",
    )


## --- §12 « Jobs d'un document » : SEQ-16 (T-061) ---------------------------------------------
#
# SEQ-16 énonce que l'API doit permettre de lister les jobs d'un document, du plus récent au
# plus ancien, avec un statut dérivé (SEQ-14, SEQ-15) et un accès conforme à ROLE-13. Avant cette
# route, le `job_id` n'existait que dans la réponse de `POST /jobs`, perdue dès que l'écran de
# lancement était quitté : l'écran de suivi des jobs d'UI-20 était inatteignable sans lui.


def test_get_document_jobs_lists_jobs_most_recent_first(
    client: TestClient, fake_state_store: FakeStateStore, fake_clock: FakeClock
) -> None:
    """Vérifie SEQ-16 : `GET /books/{slug}/jobs` renvoie les jobs d'un document, du plus
    récent au plus ancien — un document a pu être ingéré plusieurs fois (NAM-12)."""
    register_user(fake_state_store, "owner-1", Role.ONESHOT)
    register_book(fake_state_store, "mon-livre-11111111", "owner-1")
    for index, (job_id, offset) in enumerate((("job-oldest", 0), ("job-newest", 1))):
        fake_state_store.save_job(
            IngestionJob(
                id=job_id,
                slug="mon-livre-11111111",
                version=index + 1,
                user_id="owner-1",
                mode=JobMode.ONESHOT,
                llm_schedule=LlmSchedule.NOW,
                review_gate=ReviewGate.REQUIRED,
                status=StepStatus.PENDING,
                sequence=Sequence.A,
                steps=[JobStep(step=step) for step in (*SEQUENCE_A, *SEQUENCE_B)],
                created_at=fake_clock.now() + timedelta(days=offset),
            )
        )

    response = client.get("/books/mon-livre-11111111/jobs", headers=auth_header("owner-1"))

    assert response.status_code == 200, response.text
    assert [job["id"] for job in response.json()] == ["job-newest", "job-oldest"]


def test_get_document_jobs_serves_the_derived_status(
    client: TestClient,
    fake_state_store: FakeStateStore,
    fake_storage: FakeSignedStorage,
    fake_clock: FakeClock,
) -> None:
    """Vérifie SEQ-16 et SEQ-15 : le statut servi par `GET /books/{slug}/jobs` est **dérivé**
    des étapes, et non la valeur enregistrée si celle-ci est devenue périmée."""
    job_id = _created_job(client, fake_state_store, fake_storage)
    runner = _runner(fake_state_store, fake_storage, fake_clock)
    runner.run_analysis(job_id)
    stale = fake_state_store.get_job(job_id)
    assert stale is not None
    fake_state_store.jobs[job_id] = stale.model_copy(update={"status": StepStatus.PENDING})

    body = client.get(
        f"/books/{expected_slug('Mon Livre.pdf')}/jobs", headers=auth_header("owner-1")
    ).json()

    assert len(body) == 1
    assert body[0]["status"] == "done"


def test_get_document_jobs_of_another_user_is_not_found(
    client: TestClient, fake_state_store: FakeStateStore, fake_clock: FakeClock
) -> None:
    """Vérifie SEQ-16 et ROLE-13 : les jobs d'un document d'un autre utilisateur sont
    introuvables (404), et non refusés (403) — l'existence du document n'est pas révélée,
    même convention que `visible_book` pour tout autre écran (NFR-30, NFR-31)."""
    register_user(fake_state_store, "owner-1", Role.ONESHOT)
    register_user(fake_state_store, "intrus", Role.ONESHOT)
    register_book(fake_state_store, "prive-11111111", "owner-1")
    fake_state_store.save_job(
        IngestionJob(
            id="job-prive",
            slug="prive-11111111",
            version=1,
            user_id="owner-1",
            mode=JobMode.ONESHOT,
            llm_schedule=LlmSchedule.NOW,
            review_gate=ReviewGate.REQUIRED,
            status=StepStatus.PENDING,
            sequence=Sequence.A,
            steps=[JobStep(step=step) for step in (*SEQUENCE_A, *SEQUENCE_B)],
            created_at=fake_clock.now(),
        )
    )

    response = client.get("/books/prive-11111111/jobs", headers=auth_header("intrus"))

    assert response.status_code == 404, response.text
    assert response.json()["error"]["code"] == "DOCUMENT_NOT_FOUND"


def test_get_document_jobs_of_an_unknown_document_is_not_found(
    client: TestClient, fake_state_store: FakeStateStore
) -> None:
    """Vérifie SEQ-16 : `GET /books/{slug}/jobs` répond 404 pour un document inexistant,
    sans jamais lever à cause d'une liste de jobs vide."""
    register_user(fake_state_store, "owner-1", Role.ONESHOT)

    response = client.get("/books/aucun-document-00000000/jobs", headers=auth_header("owner-1"))

    assert response.status_code == 404, response.text
