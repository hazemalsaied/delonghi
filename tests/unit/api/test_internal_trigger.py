"""Vérifie API-06, ARCH-40, ARCH-06, EVT-01, P11-07 : la route de déclenchement
`POST /internal/pubsub/{event}` (DEC-31, ADR-031).

Elle n'est pas publique : elle exige le jeton OIDC du compte de service de la
souscription Pub/Sub et refuse un jeton Firebase. Elle n'exécute aucune étape du
pipeline : elle se limite à démarrer le Cloud Run Job de la séquence voulue, en
passant `DELONGHI_JOB_IDS` par les `containerOverrides`. Enfin son traitement est
idempotent, Pub/Sub pouvant livrer deux fois le même message.

Aucun appel réseau (QA-06) : `FakeOidcVerifier` et `FakeJobLauncher`
(`tests/unit/api/conftest.py`) remplacent `GoogleOidcVerifier` et
`CloudRunJobLauncher`, qui ne sont jamais instanciés ici.
"""

from __future__ import annotations

import base64
import io
import json
import logging
from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient

from delonghi.core.logging import JsonFormatter
from delonghi.core.models import IngestionJob, JobStep
from delonghi.core.models.base import SCHEMA_VERSION
from delonghi.core.models.enums import (
    DocumentState,
    JobMode,
    LlmSchedule,
    ReviewGate,
    Sequence,
    StepStatus,
)
from delonghi.core.steps import SEQUENCE_A, SEQUENCE_B
from tests.fakes import FakeStateStore
from tests.unit.api.conftest import (
    TRIGGER_AUDIENCE,
    TRIGGER_SERVICE_ACCOUNT,
    WORKER_JOBS,
    FakeJobLauncher,
    FakeOidcVerifier,
    FakeSignedStorage,
    auth_header,
    register_book,
)

SLUG = "le-petit-prince-a71c0e94"
NOW = datetime(2026, 1, 5, 12, 0, tzinfo=UTC)


def pubsub_header(email: str = TRIGGER_SERVICE_ACCOUNT) -> dict[str, str]:
    """En-tête `Authorization` reconnu par `FakeOidcVerifier` (jeton OIDC Google)."""
    return {"Authorization": f"Bearer oidc:{email}"}


def envelope(
    event: str,
    *,
    payload: dict[str, Any] | None = None,
    slug: str = SLUG,
    message_id: str = "m-1",
    data: str | None = None,
) -> dict[str, Any]:
    """Enveloppe push Pub/Sub dont `data` est un événement EVT-01 encodé en base64."""
    if data is None:
        body = {
            "schema_version": SCHEMA_VERSION,
            "event": event,
            "slug": slug,
            "version": 1,
            "timestamp": NOW.isoformat(),
            "payload": payload if payload is not None else {"job_id": "job-1"},
        }
        data = base64.b64encode(json.dumps(body).encode("utf-8")).decode("ascii")
    return {
        "message": {"data": data, "messageId": message_id},
        "subscription": f"projects/delonghi-test/subscriptions/{event.replace('.', '-')}-trigger",
    }


def _job(
    *,
    status: StepStatus = StepStatus.PENDING,
    sequence: Sequence = Sequence.A,
    steps: tuple[str, ...] = SEQUENCE_A,
    step_status: StepStatus = StepStatus.PENDING,
) -> IngestionJob:
    return IngestionJob(
        id="job-1",
        slug=SLUG,
        version=1,
        user_id="owner-1",
        mode=JobMode.BATCH,
        llm_schedule=LlmSchedule.NOW,
        review_gate=ReviewGate.REQUIRED,
        status=status,
        sequence=sequence,
        steps=[JobStep(step=step, status=step_status) for step in steps],
        created_at=NOW,
    )


def _register(
    store: FakeStateStore,
    *,
    state: DocumentState = DocumentState.ANALYSIS_PENDING,
    **job_kwargs: Any,
) -> IngestionJob:
    register_book(store, SLUG, "owner-1", state=state)
    job = _job(**job_kwargs)
    store.save_job(job)
    return job


def _assert_error_shape(body: dict[str, Any]) -> None:
    """Format unique des erreurs de l'API (API-05)."""
    assert set(body.keys()) == {"error"}
    error = body["error"]
    assert isinstance(error["code"], str) and error["code"]
    assert isinstance(error["message"], str) and error["message"]
    assert "details" in error


# --- API-06 : la route n'est pas publique -------------------------------------------------------


def test_an_anonymous_call_is_refused(
    client: TestClient, fake_state_store: FakeStateStore, fake_job_launcher: FakeJobLauncher
) -> None:
    """Vérifie API-06 : la route de déclenchement n'est pas accessible publiquement —
    un appel sans jeton est refusé et ne démarre aucun job."""
    _register(fake_state_store)

    response = client.post(
        "/internal/pubsub/ingestion.requested", json=envelope("ingestion.requested")
    )

    assert response.status_code in (401, 403)
    assert fake_job_launcher.calls == []
    _assert_error_shape(response.json())


def test_a_firebase_token_is_refused(
    client: TestClient, fake_state_store: FakeStateStore, fake_job_launcher: FakeJobLauncher
) -> None:
    """Vérifie API-06 : la route NE DOIT PAS accepter un jeton Firebase Authentication —
    même celui d'un utilisateur par ailleurs valide pour les autres routes."""
    _register(fake_state_store)

    response = client.post(
        "/internal/pubsub/ingestion.requested",
        json=envelope("ingestion.requested"),
        headers=auth_header("owner-1", "owner-1@example.test"),
    )

    assert response.status_code in (401, 403)
    assert fake_job_launcher.calls == []


def test_a_verified_caller_that_is_not_the_subscription_service_account_is_refused(
    client: TestClient, fake_state_store: FakeStateStore, fake_job_launcher: FakeJobLauncher
) -> None:
    """Vérifie API-06 : seul le compte de service de la souscription est accepté ; un
    jeton OIDC valide émis pour un autre compte de service est refusé en 403."""
    _register(fake_state_store)

    response = client.post(
        "/internal/pubsub/ingestion.requested",
        json=envelope("ingestion.requested"),
        headers=pubsub_header("someone-else@delonghi-test.iam.gserviceaccount.com"),
    )

    assert response.status_code == 403
    assert fake_job_launcher.calls == []
    _assert_error_shape(response.json())


def test_an_anonymous_call_is_refused_before_its_body_is_examined(
    client: TestClient, fake_state_store: FakeStateStore
) -> None:
    """Vérifie API-06 : la route n'est pas publique — un appelant sans jeton est refusé
    sur son authentification, et non renseigné sur la forme du corps attendu."""
    _register(fake_state_store)

    response = client.post("/internal/pubsub/ingestion.requested", json={"nonsense": 1})

    assert response.status_code in (401, 403)


def test_a_deployment_without_an_expected_service_account_accepts_nobody(
    api_deps: Any, fake_state_store: FakeStateStore, fake_job_launcher: FakeJobLauncher
) -> None:
    """Vérifie API-06 : la route DOIT exiger le jeton du compte de service de la
    souscription ; une configuration qui ne nomme aucun compte attendu ne doit pas
    accepter n'importe quel appelant Google — tout détenteur d'un compte de service,
    dans n'importe quel projet, peut forger un jeton OIDC pour une audience donnée."""
    from delonghi.api.app import create_app

    api_deps.trigger_service_account = ""
    client = TestClient(create_app(api_deps), raise_server_exceptions=False)
    _register(fake_state_store)

    response = client.post(
        "/internal/pubsub/ingestion.requested",
        json=envelope("ingestion.requested"),
        headers=pubsub_header("attacker@other-project.iam.gserviceaccount.com"),
    )

    assert response.status_code == 403
    assert fake_job_launcher.calls == []


def test_a_deployment_without_a_configured_launcher_never_runs_the_step_itself(
    api_deps: Any, fake_state_store: FakeStateStore
) -> None:
    """Vérifie API-06, ARCH-06 : sans lanceur configuré, la route échoue (Pub/Sub
    réessaiera) au lieu d'exécuter l'étape elle-même dans le cycle de la requête."""
    from delonghi.api.app import create_app

    api_deps.job_launcher = None
    client = TestClient(create_app(api_deps), raise_server_exceptions=False)
    _register(fake_state_store)

    response = client.post(
        "/internal/pubsub/ingestion.requested",
        json=envelope("ingestion.requested"),
        headers=pubsub_header(),
    )

    assert response.status_code == 500
    _assert_error_shape(response.json())
    job = fake_state_store.get_job("job-1")
    assert job is not None
    assert [entry.status for entry in job.steps] == [StepStatus.PENDING] * len(SEQUENCE_A)


def test_the_configured_audience_is_passed_to_the_verifier(
    client: TestClient, fake_state_store: FakeStateStore, fake_oidc_verifier: FakeOidcVerifier
) -> None:
    """Vérifie API-06 : le jeton est vérifié pour l'audience configurée du déploiement,
    la même que celle de la souscription Pub/Sub."""
    _register(fake_state_store)

    client.post(
        "/internal/pubsub/ingestion.requested",
        json=envelope("ingestion.requested"),
        headers=pubsub_header(),
    )

    assert fake_oidc_verifier.audiences == [TRIGGER_AUDIENCE]


# --- ARCH-40, EVT-01 : l'aiguillage événement → Cloud Run Job -----------------------------------


def test_ingestion_requested_launches_the_analysis_job(
    client: TestClient, fake_state_store: FakeStateStore, fake_job_launcher: FakeJobLauncher
) -> None:
    """Vérifie ARCH-40, EVT-01 : `ingestion.requested` démarre le Cloud Run Job de la
    séquence d'analyse, avec le `job_id` du payload dans `DELONGHI_JOB_IDS`."""
    _register(fake_state_store)

    response = client.post(
        "/internal/pubsub/ingestion.requested",
        json=envelope("ingestion.requested"),
        headers=pubsub_header(),
    )

    assert response.status_code == 200
    assert len(fake_job_launcher.calls) == 1
    call = fake_job_launcher.calls[0]
    assert call.job == WORKER_JOBS["analysis"]
    assert call.args == ("delonghi.worker.analysis",)
    assert call.env["DELONGHI_JOB_IDS"] == "job-1"


def test_generation_requested_launches_the_generation_job(
    client: TestClient, fake_state_store: FakeStateStore, fake_job_launcher: FakeJobLauncher
) -> None:
    """Vérifie ARCH-40, EVT-01 : `generation.requested` démarre le Cloud Run Job de la
    séquence de génération, pas celui de l'analyse."""
    _register(
        fake_state_store,
        state=DocumentState.GENERATION_SCHEDULED,
        sequence=Sequence.B,
        steps=SEQUENCE_B,
    )

    response = client.post(
        "/internal/pubsub/generation.requested",
        json=envelope("generation.requested"),
        headers=pubsub_header(),
    )

    assert response.status_code == 200
    assert len(fake_job_launcher.calls) == 1
    call = fake_job_launcher.calls[0]
    assert call.job == WORKER_JOBS["generation"]
    assert call.args == ("delonghi.worker.generation",)
    assert call.env["DELONGHI_JOB_IDS"] == "job-1"


@pytest.mark.parametrize(
    "event",
    ["step.completed", "analysis.completed", "analysis.validated", "book.ingested", "book.updated"],
)
def test_a_non_triggering_event_is_acknowledged_without_launching_anything(
    event: str,
    client: TestClient,
    fake_state_store: FakeStateStore,
    fake_job_launcher: FakeJobLauncher,
) -> None:
    """Vérifie EVT-01, API-06 : un événement du §15 qui ne déclenche aucun worker est
    acquitté en 200 (sinon Pub/Sub le redélivrerait indéfiniment) et ne démarre rien."""
    _register(fake_state_store)

    response = client.post(
        f"/internal/pubsub/{event}", json=envelope(event), headers=pubsub_header()
    )

    assert response.status_code == 200
    assert response.json()["status"] == "ignored"
    assert fake_job_launcher.calls == []


@pytest.mark.parametrize(
    ("name", "body"),
    [
        ("invalid base64", {"message": {"data": "!!not-base64!!", "messageId": "m-1"}}),
        (
            "not json",
            {
                "message": {
                    "data": base64.b64encode(b"{not json").decode("ascii"),
                    "messageId": "m-1",
                }
            },
        ),
        ("no message", {"subscription": "projects/p/subscriptions/s"}),
    ],
)
def test_an_unreadable_envelope_is_rejected_in_the_api_error_format(
    name: str,
    body: dict[str, Any],
    client: TestClient,
    fake_state_store: FakeStateStore,
    fake_job_launcher: FakeJobLauncher,
) -> None:
    """Vérifie EVT-01, API-05 : une enveloppe push illisible est refusée en 422 au format
    d'erreur unique de l'API, sans démarrer de job."""
    _register(fake_state_store)

    response = client.post(
        "/internal/pubsub/ingestion.requested", json=body, headers=pubsub_header()
    )

    assert response.status_code == 422, name
    _assert_error_shape(response.json())
    assert fake_job_launcher.calls == []


def test_an_event_without_a_job_id_is_rejected(
    client: TestClient, fake_state_store: FakeStateStore, fake_job_launcher: FakeJobLauncher
) -> None:
    """Vérifie EVT-01 : `ingestion.requested` porte un `job_id` (§15) ; sans lui, rien
    n'est lançable et la demande est refusée en 422."""
    _register(fake_state_store)

    response = client.post(
        "/internal/pubsub/ingestion.requested",
        json=envelope("ingestion.requested", payload={}),
        headers=pubsub_header(),
    )

    assert response.status_code == 422
    _assert_error_shape(response.json())
    assert fake_job_launcher.calls == []


def test_an_envelope_that_contradicts_the_url_is_rejected(
    client: TestClient, fake_state_store: FakeStateStore, fake_job_launcher: FakeJobLauncher
) -> None:
    """Vérifie API-06, EVT-01 : l'événement de l'enveloppe doit correspondre au segment
    d'URL de la souscription ; une incohérence est refusée, pas devinée."""
    _register(fake_state_store)

    response = client.post(
        "/internal/pubsub/ingestion.requested",
        json=envelope("generation.requested"),
        headers=pubsub_header(),
    )

    assert response.status_code == 422
    _assert_error_shape(response.json())
    assert fake_job_launcher.calls == []


# --- API-06, ARCH-06 : aucune étape exécutée dans le cycle de la requête ------------------------


def test_the_route_runs_no_pipeline_step(
    client: TestClient,
    fake_state_store: FakeStateStore,
    fake_storage: FakeSignedStorage,
    fake_job_launcher: FakeJobLauncher,
) -> None:
    """Vérifie API-06, ARCH-06 : la route se limite à démarrer le Job — aucune étape ne
    change d'état, le document ne bouge pas et aucun artefact n'est écrit."""
    _register(fake_state_store)
    before = fake_state_store.get_job("job-1")
    assert before is not None

    client.post(
        "/internal/pubsub/ingestion.requested",
        json=envelope("ingestion.requested"),
        headers=pubsub_header(),
    )

    job = fake_state_store.get_job("job-1")
    assert job is not None
    assert [entry.status for entry in job.steps] == [StepStatus.PENDING] * len(SEQUENCE_A)
    assert job.status is StepStatus.PENDING
    book = fake_state_store.get_book(SLUG)
    assert book is not None and book.state is DocumentState.ANALYSIS_PENDING
    assert list(fake_storage.list(f"runs/{SLUG}/")) == []
    assert len(fake_job_launcher.calls) == 1


# --- API-06 : idempotence du déclenchement ------------------------------------------------------


def test_a_second_delivery_of_the_same_message_does_not_relaunch_the_job(
    client: TestClient, fake_state_store: FakeStateStore, fake_job_launcher: FakeJobLauncher
) -> None:
    """Vérifie API-06 : Pub/Sub peut livrer deux fois le même message ; le second
    déclenchement d'un job déjà en cours ne duplique pas le travail."""
    job = _register(fake_state_store)
    message = envelope("ingestion.requested")

    first = client.post(
        "/internal/pubsub/ingestion.requested", json=message, headers=pubsub_header()
    )
    assert first.status_code == 200
    # Le worker a démarré : le job est passé `running`, comme après une vraie exécution.
    fake_state_store.save_job(job.model_copy(update={"status": StepStatus.RUNNING}))

    second = client.post(
        "/internal/pubsub/ingestion.requested", json=message, headers=pubsub_header()
    )

    assert second.status_code == 200
    assert second.json()["status"] == "already-started"
    assert len(fake_job_launcher.calls) == 1


def test_an_immediate_duplicate_delivery_does_not_start_a_second_execution(
    client: TestClient, fake_state_store: FakeStateStore, fake_job_launcher: FakeJobLauncher
) -> None:
    """Vérifie API-06 : le traitement DOIT être idempotent pour un même message, y
    compris redélivré avant que le worker ait démarré (le Job met quelques secondes à
    s'initialiser, et la souscription réessaie au bout de 10 s). Deux exécutions
    concurrentes sur le même job doubleraient la dépense de modèles (NFR-01)."""
    _register(fake_state_store)
    message = envelope("ingestion.requested", message_id="m-42")

    client.post("/internal/pubsub/ingestion.requested", json=message, headers=pubsub_header())
    second = client.post(
        "/internal/pubsub/ingestion.requested", json=message, headers=pubsub_header()
    )

    assert second.status_code == 200
    assert len(fake_job_launcher.calls) == 1


def test_a_late_redelivery_of_a_handled_message_is_still_ignored(
    client: TestClient, fake_state_store: FakeStateStore, fake_job_launcher: FakeJobLauncher
) -> None:
    """Vérifie API-06 : la marque de livraison traitée ne s'efface pas, donc une
    redélivrance tardive — longtemps après que le travail a été fait — ne relance rien."""
    _register(fake_state_store)
    payload = envelope("ingestion.requested")

    first = client.post(
        "/internal/pubsub/ingestion.requested", json=payload, headers=pubsub_header()
    )
    assert first.json()["status"] == "started"

    late = client.post(
        "/internal/pubsub/ingestion.requested", json=payload, headers=pubsub_header()
    )

    assert late.status_code == 200
    assert late.json()["status"] == "already-started"
    assert len(fake_job_launcher.calls) == 1


def test_a_job_left_running_by_a_crash_can_still_be_triggered_again(
    client: TestClient, fake_state_store: FakeStateStore, fake_job_launcher: FakeJobLauncher
) -> None:
    """Vérifie API-06, SEQ-02 : l'idempotence porte sur la **livraison**, pas sur l'état
    du job.

    Se fier à une étape laissée `running` bloquerait définitivement un job dont le
    conteneur a crashé, alors que SEQ-02 prévoit justement de pouvoir le relancer.
    Un **nouveau** message doit donc partir, même si une étape paraît en cours.
    """
    job = _register(fake_state_store)
    steps = [
        entry.model_copy(update={"status": StepStatus.RUNNING}) if entry.step == "P0" else entry
        for entry in job.steps
    ]
    fake_state_store.save_job(job.model_copy(update={"steps": steps}))

    response = client.post(
        "/internal/pubsub/ingestion.requested",
        json=envelope("ingestion.requested", message_id="after-the-crash"),
        headers=pubsub_header(),
    )

    assert response.status_code == 200
    assert response.json()["status"] == "started"
    assert len(fake_job_launcher.calls) == 1


# --- P11-07 : la demande de traduction voyage jusqu'au worker -----------------------------------


def test_only_the_job_ids_travel_in_the_job_environment(
    client: TestClient, fake_state_store: FakeStateStore, fake_job_launcher: FakeJobLauncher
) -> None:
    """Vérifie SCH-10, P11-07 : la route ne transmet que les identifiants de jobs.

    Les paramètres d'une traduction ponctuelle sont persistés sur le `JobStep` par
    `POST /books/{slug}/translations`, et non passés en surcharge d'environnement :
    une surcharge ne survivrait pas à un report heures creuses, puisque la reprise
    Cloud Scheduler ne voit que le job.
    """
    _register(
        fake_state_store,
        state=DocumentState.COMPLETED,
        sequence=Sequence.B,
        steps=SEQUENCE_B,
    )

    response = client.post(
        "/internal/pubsub/generation.requested",
        json=envelope(
            "generation.requested",
            payload={
                "job_id": "job-1",
                "node_id": "n1",
                "target_lang": "eng",
                "profile_id": "profil-1",
            },
        ),
        headers=pubsub_header(),
    )

    assert response.status_code == 200
    assert fake_job_launcher.calls[0].env == {"DELONGHI_JOB_IDS": "job-1"}


def test_a_generation_without_a_translation_request_carries_no_translation_variable(
    client: TestClient, fake_state_store: FakeStateStore, fake_job_launcher: FakeJobLauncher
) -> None:
    """Vérifie P11-07 : une génération ordinaire ne porte aucune variable de traduction
    ciblée, sinon le worker traduirait une cible que personne n'a demandée."""
    _register(
        fake_state_store,
        state=DocumentState.GENERATION_SCHEDULED,
        sequence=Sequence.B,
        steps=SEQUENCE_B,
    )

    client.post(
        "/internal/pubsub/generation.requested",
        json=envelope("generation.requested", payload={"job_id": "job-1"}),
        headers=pubsub_header(),
    )

    env = fake_job_launcher.calls[0].env
    assert "DELONGHI_TRANSLATE_NODE" not in env
    assert "DELONGHI_TRANSLATE_LANG" not in env


def test_an_ignored_trigger_is_logged_with_its_document_and_its_job(
    client: TestClient, fake_state_store: FakeStateStore, fake_job_launcher: FakeJobLauncher
) -> None:
    """Vérifie NFR-40, API-06 : la ligne de journal d'un déclenchement ignoré porte `slug` et
    `job_id` en champs JSON.

    Un événement acquitté sans rien lancer — le job a été purgé — est exactement ce qu'on
    vient chercher dans les journaux quand une ingestion n'a pas démarré. Avec les
    identifiants interpolés dans le texte du message, une recherche par `job_id` ne trouve
    rien.
    """
    _register(fake_state_store)

    sink = io.StringIO()
    handler = logging.StreamHandler(sink)
    handler.setFormatter(JsonFormatter())
    logging.root.addHandler(handler)
    previous = logging.root.level
    logging.root.setLevel(logging.DEBUG)
    try:
        response = client.post(
            "/internal/pubsub/ingestion.requested",
            # Un `job_id` que le store ne connaît pas : l'événement est acquitté sans
            # rien lancer, et c'est cette ligne-là qu'on vient chercher.
            json=envelope("ingestion.requested", payload={"job_id": "job-absent"}),
            headers=pubsub_header(),
        )
    finally:
        logging.root.removeHandler(handler)
        logging.root.setLevel(previous)

    assert response.status_code == 200
    assert response.json()["status"] == "ignored"
    assert fake_job_launcher.calls == []
    records = [json.loads(line) for line in sink.getvalue().splitlines() if line.strip()]
    ignored = [record for record in records if record.get("severity") == "WARNING"]
    assert ignored, records
    assert ignored[0]["slug"] == SLUG
    assert ignored[0]["job_id"] == "job-absent"
