"""Vérifie SEQ-04, SEQ-05, SEQ-07, SEQ-12, ROLE-13, ARCH-06 : la synthèse de
revue et la validation de la séquence A.

Conventions retenues pour l'implémentation (routes non encore écrites) :
- `GET /books/{slug}/review` répond 200 avec `{"toc": [...], "summary_plan": {...},
  "alerts": [...], "low_confidence_pages": [int, …]}` ;
- `POST /books/{slug}/validate` répond 200, corps `{"changed": [str, …]}`.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from delonghi.core import paths
from delonghi.core.models import (
    IngestionJob,
    JobStep,
    PageText,
    QualityAlert,
    SummaryPlan,
    TocEntry,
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
    TocEntryStatus,
)
from delonghi.core.models.provenance import Provenance
from delonghi.core.steps import SEQUENCE_B
from tests.fakes import FakeClock, FakeEventPublisher, FakeStateStore, FakeStorage
from tests.unit.api.conftest import auth_header, register_book, register_user

SLUG = "livre-11111111"
RUNNING_OR_FINISHED = {StepStatus.RUNNING, StepStatus.DONE, StepStatus.FAILED}


def _toc() -> list[TocEntry]:
    return [
        TocEntry(
            id="t1",
            title="Chapitre premier",
            level=1,
            pdf_page=10,
            status=TocEntryStatus.VERIFIED,
            source=Provenance.EXTRACTED,
        )
    ]


def _plan() -> SummaryPlan:
    return SummaryPlan(
        strategy=SummaryStrategy.CHAPTERS,
        rationale="un résumé par chapitre",
        source=Provenance.MANUAL,
    )


def _awaiting_validation(
    fake_state_store: FakeStateStore,
    fake_clock: FakeClock,
    *,
    owner: str,
    state: DocumentState = DocumentState.AWAITING_VALIDATION,
) -> None:
    register_book(
        fake_state_store,
        SLUG,
        owner,
        state=state,
        summary_plan=_plan(),
        toc=_toc(),
        validation=Validation(
            alerts=[QualityAlert(code="TOC_LOW_CONFIDENCE", message="à vérifier")]
        ),
    )
    fake_state_store.save_job(
        IngestionJob(
            id="job-1",
            slug=SLUG,
            version=1,
            user_id=owner,
            mode=JobMode.ONESHOT,
            llm_schedule=LlmSchedule.NOW,
            review_gate=ReviewGate.REQUIRED,
            status=StepStatus.PENDING,
            sequence=Sequence.A,
            steps=[JobStep(step=step) for step in SEQUENCE_B],
            created_at=fake_clock.now(),
        )
    )


def test_review_returns_toc_plan_and_alerts(
    client: TestClient, fake_state_store: FakeStateStore, fake_clock: FakeClock
) -> None:
    """Vérifie SEQ-04, SEQ-09 : `GET /books/{slug}/review` renvoie la TDM vérifiée, le plan de résumés et les alertes de qualité."""
    register_user(fake_state_store, "owner-1")
    _awaiting_validation(fake_state_store, fake_clock, owner="owner-1")

    response = client.get(f"/books/{SLUG}/review", headers=auth_header("owner-1"))

    assert response.status_code == 200, response.text
    body = response.json()
    assert [entry["id"] for entry in body["toc"]] == ["t1"]
    assert body["summary_plan"]["strategy"] == "chapters"
    assert [alert["code"] for alert in body["alerts"]] == ["TOC_LOW_CONFIDENCE"]


def test_review_reports_the_low_confidence_pages_of_the_extraction(
    client: TestClient,
    fake_state_store: FakeStateStore,
    fake_clock: FakeClock,
    fake_storage: FakeStorage,
) -> None:
    """Vérifie P5-08, §12 : la synthèse de revue signale les pages à faible confiance.

    Le repli vision est désactivé par défaut : P5 marque alors `low_confidence: true` la
    page qu'il a mal lue au lieu de la retraiter, et P5-08 exige que ces pages soient
    « signalées lors de la revue ». Une synthèse qui les tait demande à un humain
    d'approuver une extraction en lui cachant les pages les moins sûres.

    Les pages sont lues dans l'artefact de P5 par `core.review.review_summary`, la même
    fonction que `delonghi review` : les deux ne peuvent donc pas diverger.
    """
    register_user(fake_state_store, "owner-1")
    _awaiting_validation(fake_state_store, fake_clock, owner="owner-1")
    lines = [
        PageText(
            index=index,
            text="…",
            engine="text_layer",
            confidence=confidence,
            low_confidence=low,
        ).model_dump_json()
        for index, confidence, low in [(1, 0.95, False), (2, 0.41, True), (3, 0.52, True)]
    ]
    fake_storage.write(
        paths.step_file(SLUG, 1, "P5", "pages.jsonl"),
        ("\n".join(lines) + "\n").encode("utf-8"),
    )

    response = client.get(f"/books/{SLUG}/review", headers=auth_header("owner-1"))

    assert response.status_code == 200, response.text
    assert response.json()["low_confidence_pages"] == [2, 3]


def test_review_without_an_extraction_reports_no_low_confidence_page(
    client: TestClient, fake_state_store: FakeStateStore, fake_clock: FakeClock
) -> None:
    """Vérifie P5-08, §12 : un document dont P5 n'a pas encore écrit son artefact ne
    signale aucune page à faible confiance, et la synthèse répond quand même.

    La revue sert aussi à comprendre pourquoi un document est bloqué : la faire échouer
    parce qu'une étape en amont n'a rien produit la rendrait inutile au moment où elle
    est le plus utile.
    """
    register_user(fake_state_store, "owner-1")
    _awaiting_validation(fake_state_store, fake_clock, owner="owner-1")

    response = client.get(f"/books/{SLUG}/review", headers=auth_header("owner-1"))

    assert response.status_code == 200, response.text
    assert response.json()["low_confidence_pages"] == []


def test_review_of_another_users_document_is_not_found(
    client: TestClient, fake_state_store: FakeStateStore, fake_clock: FakeClock
) -> None:
    """Vérifie ROLE-13 : la revue d'un document d'un autre utilisateur est introuvable (404)."""
    register_user(fake_state_store, "owner-1")
    register_user(fake_state_store, "owner-2")
    _awaiting_validation(fake_state_store, fake_clock, owner="owner-2")

    response = client.get(f"/books/{SLUG}/review", headers=auth_header("owner-1"))

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "DOCUMENT_NOT_FOUND"


def test_validate_records_author_timestamp_and_changes(
    client: TestClient, fake_state_store: FakeStateStore, fake_clock: FakeClock
) -> None:
    """Vérifie SEQ-04, SEQ-05 : la validation enregistre l'auteur, l'horodatage issu de l'horloge et la liste des éléments modifiés."""
    register_user(fake_state_store, "owner-1")
    _awaiting_validation(fake_state_store, fake_clock, owner="owner-1")

    response = client.post(
        f"/books/{SLUG}/validate",
        json={"changed": ["toc", "summary_plan"]},
        headers=auth_header("owner-1"),
    )

    assert response.status_code == 200, response.text
    book = fake_state_store.get_book(SLUG)
    assert book is not None
    assert book.validation.validated_by == "owner-1"
    assert book.validation.validated_at == fake_clock.now()
    assert book.validation.changed == ["toc", "summary_plan"]


def test_validate_moves_the_document_to_generation_scheduled(
    client: TestClient, fake_state_store: FakeStateStore, fake_clock: FakeClock
) -> None:
    """Vérifie SEQ-07, SEQ-12 : la validation fait passer le document de `awaiting_validation` à `generation_scheduled`."""
    register_user(fake_state_store, "owner-1")
    _awaiting_validation(fake_state_store, fake_clock, owner="owner-1")

    client.post(f"/books/{SLUG}/validate", json={"changed": []}, headers=auth_header("owner-1"))

    book = fake_state_store.get_book(SLUG)
    assert book is not None
    assert book.state is DocumentState.GENERATION_SCHEDULED


def test_validate_publishes_analysis_validated_then_generation_requested(
    client: TestClient,
    fake_state_store: FakeStateStore,
    fake_clock: FakeClock,
    fake_event_publisher: FakeEventPublisher,
) -> None:
    """Vérifie SEQ-07, EVT-01 : la validation publie `analysis.validated` puis `generation.requested`, avec les payloads du §15."""
    register_user(fake_state_store, "owner-1")
    _awaiting_validation(fake_state_store, fake_clock, owner="owner-1")

    client.post(
        f"/books/{SLUG}/validate", json={"changed": ["toc"]}, headers=auth_header("owner-1")
    )

    events = fake_event_publisher.events
    assert [event.event for event in events] == ["analysis.validated", "generation.requested"]
    assert events[0].slug == SLUG
    assert events[0].payload["job_id"] == "job-1"
    assert events[0].payload["validated_by"] == "owner-1"
    assert events[0].payload["changed"] == ["toc"]
    assert events[1].payload["job_id"] == "job-1"
    assert "llm_schedule" in events[1].payload
    assert "scheduled_for" in events[1].payload


def test_validate_does_not_run_any_step(
    client: TestClient, fake_state_store: FakeStateStore, fake_clock: FakeClock
) -> None:
    """Vérifie ARCH-06 : la validation n'exécute aucune étape de la séquence B dans le cycle de la requête HTTP."""
    register_user(fake_state_store, "owner-1")
    _awaiting_validation(fake_state_store, fake_clock, owner="owner-1")

    response = client.post(
        f"/books/{SLUG}/validate", json={"changed": []}, headers=auth_header("owner-1")
    )

    assert response.status_code == 200, response.text
    job = fake_state_store.get_job("job-1")
    assert job is not None
    assert all(entry.started_at is None for entry in job.steps)
    assert all(entry.ended_at is None for entry in job.steps)
    assert all(entry.status not in RUNNING_OR_FINISHED for entry in job.steps)
    book = fake_state_store.get_book(SLUG)
    assert book is not None
    assert book.summaries == []


@pytest.mark.parametrize(
    "state",
    [
        DocumentState.ANALYSIS_PENDING,
        DocumentState.ANALYSIS_RUNNING,
        DocumentState.GENERATION_RUNNING,
        DocumentState.COMPLETED,
    ],
)
def test_validate_refuses_a_document_not_awaiting_validation(
    client: TestClient,
    fake_state_store: FakeStateStore,
    fake_clock: FakeClock,
    state: DocumentState,
) -> None:
    """Vérifie SEQ-12 : valider un document qui n'est pas à l'état `awaiting_validation` est refusé avec le code `INVALID_STATE_TRANSITION`."""
    register_user(fake_state_store, "owner-1")
    _awaiting_validation(fake_state_store, fake_clock, owner="owner-1", state=state)

    response = client.post(
        f"/books/{SLUG}/validate", json={"changed": []}, headers=auth_header("owner-1")
    )

    assert response.status_code == 400, response.text
    assert response.json()["error"]["code"] == "INVALID_STATE_TRANSITION"
    book = fake_state_store.get_book(SLUG)
    assert book is not None
    assert book.state is state


def test_validate_is_allowed_to_an_admin(
    client: TestClient, fake_state_store: FakeStateStore, fake_clock: FakeClock
) -> None:
    """Vérifie SEQ-04 : un `admin` peut valider un document dont il n'est pas le propriétaire."""
    register_user(fake_state_store, "owner-2")
    register_user(fake_state_store, "root", Role.ADMIN)
    _awaiting_validation(fake_state_store, fake_clock, owner="owner-2")

    response = client.post(
        f"/books/{SLUG}/validate", json={"changed": []}, headers=auth_header("root")
    )

    assert response.status_code == 200, response.text
    book = fake_state_store.get_book(SLUG)
    assert book is not None
    assert book.validation.validated_by == "root"


def test_validate_by_another_tester_is_not_found(
    client: TestClient,
    fake_state_store: FakeStateStore,
    fake_clock: FakeClock,
    fake_event_publisher: FakeEventPublisher,
) -> None:
    """Vérifie SEQ-04, ROLE-13 : un autre `tester` que le propriétaire ne peut pas valider ; le document est introuvable pour lui (404) et reste en attente."""
    register_user(fake_state_store, "owner-2")
    register_user(fake_state_store, "tester-1")
    _awaiting_validation(fake_state_store, fake_clock, owner="owner-2")

    response = client.post(
        f"/books/{SLUG}/validate", json={"changed": []}, headers=auth_header("tester-1")
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "DOCUMENT_NOT_FOUND"
    book = fake_state_store.get_book(SLUG)
    assert book is not None
    assert book.state is DocumentState.AWAITING_VALIDATION
    assert fake_event_publisher.events == []


def test_validate_merges_what_review_already_recorded(
    client: TestClient, fake_state_store: FakeStateStore, fake_clock: FakeClock
) -> None:
    """Vérifie SEQ-05 : la validation conserve les éléments déjà marqués comme modifiés
    pendant la revue (TDM, plan, type de document) et y ajoute ceux du corps, sans les écraser."""
    register_user(fake_state_store, "owner-1")
    _awaiting_validation(fake_state_store, fake_clock, owner="owner-1")
    book = fake_state_store.get_book(SLUG)
    assert book is not None
    fake_state_store.save_book(
        book.model_copy(
            update={"validation": book.validation.model_copy(update={"changed": ["toc"]})}
        )
    )

    client.post(
        f"/books/{SLUG}/validate",
        json={"changed": ["summary_plan"]},
        headers=auth_header("owner-1"),
    )

    updated = fake_state_store.get_book(SLUG)
    assert updated is not None
    assert updated.validation.changed == ["toc", "summary_plan"]
