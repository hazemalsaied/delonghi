"""Vérifie `POST /books/{slug}/steps/{step}/rerun` (STEP-09, ARCH-06, §12).

Deux choses décident de ce qui se passe, et les deux sont testées ici :

- **ce que la relance invalide** : les étapes qui dépendent de celle relancée repassent
  `pending`. Une règle positionnelle (« tout ce qui suit ») serait fausse : rien ne
  dépend de P2, donc relancer la couverture n'invalide rien, alors que relancer P6
  invalide tout à partir de P7 ;
- **quel worker réveiller** : une étape de la séquence A va à `worker-analysis`
  (`ingestion.requested`), une étape de la séquence B à `worker-generation`
  (`generation.requested`). Publier le mauvais réveille un worker qui n'exécutera jamais
  l'étape demandée — et re-déroulerait l'autre séquence à la place.

La route n'exécute rien (ARCH-06) : elle marque, elle publie, le worker exécute.

Aucun appel réseau (QA-06).
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from delonghi.core.events import GENERATION_REQUESTED, INGESTION_REQUESTED
from delonghi.core.models import DocumentState, IngestionJob, JobStep
from delonghi.core.models.enums import (
    JobMode,
    LlmSchedule,
    ReviewGate,
    Role,
    Sequence,
    StepStatus,
)
from delonghi.core.steps import SEQUENCE_A, SEQUENCE_B
from tests.fakes import FakeClock, FakeEventPublisher, FakeStateStore
from tests.unit.api.conftest import auth_header, register_book, register_user

SLUG = "livre-58000002"
OWNER = "owner-1"
ALL_STEPS = (*SEQUENCE_A, *SEQUENCE_B)

DEPENDENTS_OF_P6 = ("P7", "P8", "P9", "P10", "P11", "P12", "P13")
"""Les dépendants transitifs de P6, d'après le graphe réel du §5."""

NON_DEPENDENTS_OF_P6 = ("P0", "P1", "P2", "P3", "P4", "P5")


def _ready(
    state_store: FakeStateStore, clock: FakeClock, *, owner: str = OWNER, role: Role = Role.ONESHOT
) -> IngestionJob:
    register_user(state_store, owner, role)
    register_book(state_store, SLUG, owner, state=DocumentState.COMPLETED, page_count=10)
    job = IngestionJob(
        id="job-1",
        slug=SLUG,
        version=1,
        user_id=owner,
        mode=JobMode.ONESHOT,
        llm_schedule=LlmSchedule.NOW,
        review_gate=ReviewGate.REQUIRED,
        status=StepStatus.DONE,
        sequence=Sequence.B,
        steps=[JobStep(step=step, status=StepStatus.DONE) for step in ALL_STEPS],
        created_at=clock.now(),
    )
    state_store.save_job(job)
    return job


def _status(state_store: FakeStateStore, step: str) -> StepStatus:
    job = state_store.get_job("job-1")
    assert job is not None
    return next(entry.status for entry in job.steps if entry.step == step)


def test_rerun_marks_the_step_itself_and_answers_202(
    client: TestClient, fake_state_store: FakeStateStore, fake_clock: FakeClock
) -> None:
    """Vérifie STEP-09 : l'étape relancée est marquée `scheduled` — c'est ainsi que le
    worker la trouve — et la réponse dit où regarder."""
    _ready(fake_state_store, fake_clock)

    response = client.post(f"/books/{SLUG}/steps/P6/rerun", headers=auth_header(OWNER))

    assert response.status_code == 202, response.text
    body = response.json()
    assert body["job_id"] == "job-1"
    assert body["step"] == "P6"
    assert _status(fake_state_store, "P6") is StepStatus.SCHEDULED


def test_rerun_invalidates_the_dependent_steps(
    client: TestClient, fake_state_store: FakeStateStore, fake_clock: FakeClock
) -> None:
    """Vérifie STEP-09 : les étapes qui dépendent de celle relancée repassent `pending`,
    et seulement elles — celles d'avant gardent leur résultat, qui reste valide."""
    _ready(fake_state_store, fake_clock)

    response = client.post(f"/books/{SLUG}/steps/P6/rerun", headers=auth_header(OWNER))

    assert response.status_code == 202, response.text
    assert sorted(response.json()["invalidated"]) == sorted(DEPENDENTS_OF_P6)
    for step in DEPENDENTS_OF_P6:
        assert _status(fake_state_store, step) is StepStatus.PENDING, step
    for step in NON_DEPENDENTS_OF_P6:
        assert _status(fake_state_store, step) is StepStatus.DONE, step


def test_rerunning_the_cover_invalidates_nothing(
    client: TestClient, fake_state_store: FakeStateStore, fake_clock: FakeClock
) -> None:
    """Vérifie STEP-09 : aucune étape ne dépend de P2, donc relancer la couverture
    n'invalide rien. Une règle positionnelle invaliderait P3 à P13 pour rien — et
    repaierait toute l'analyse (NFR-01, USE-06)."""
    _ready(fake_state_store, fake_clock)

    response = client.post(f"/books/{SLUG}/steps/P2/rerun", headers=auth_header(OWNER))

    assert response.status_code == 202, response.text
    assert response.json()["invalidated"] == []
    for step in ALL_STEPS:
        if step != "P2":
            assert _status(fake_state_store, step) is StepStatus.DONE, step


@pytest.mark.parametrize("step", ["P0", "P5", "P8"])
def test_a_sequence_a_step_wakes_the_analysis_worker(
    client: TestClient,
    fake_state_store: FakeStateStore,
    fake_clock: FakeClock,
    fake_event_publisher: FakeEventPublisher,
    step: str,
) -> None:
    """Vérifie STEP-09, ARCH-40 : une étape de la séquence A publie
    `ingestion.requested`, le seul événement qui réveille `worker-analysis`."""
    _ready(fake_state_store, fake_clock)

    response = client.post(f"/books/{SLUG}/steps/{step}/rerun", headers=auth_header(OWNER))

    assert response.status_code == 202, response.text
    assert [event.event for event in fake_event_publisher.events] == [INGESTION_REQUESTED]
    assert fake_event_publisher.events[-1].payload["job_id"] == "job-1"


@pytest.mark.parametrize("step", ["P9", "P11", "P13"])
def test_a_sequence_b_step_wakes_the_generation_worker(
    client: TestClient,
    fake_state_store: FakeStateStore,
    fake_clock: FakeClock,
    fake_event_publisher: FakeEventPublisher,
    step: str,
) -> None:
    """Vérifie STEP-09, ARCH-40 : une étape de la séquence B publie
    `generation.requested`.

    C'est `worker-generation` qui sait relancer une étape ciblée de B ;
    `ingestion.requested` réveillerait `worker-analysis`, qui ne l'exécuterait jamais et
    re-déroulerait la séquence A à la place.
    """
    _ready(fake_state_store, fake_clock)

    response = client.post(f"/books/{SLUG}/steps/{step}/rerun", headers=auth_header(OWNER))

    assert response.status_code == 202, response.text
    assert [event.event for event in fake_event_publisher.events] == [GENERATION_REQUESTED]


def test_rerun_runs_nothing_in_the_request(
    client: TestClient, fake_state_store: FakeStateStore, fake_clock: FakeClock
) -> None:
    """Vérifie ARCH-06 : la route planifie, elle n'exécute pas — aucune étape ne démarre
    et le document ne change pas d'état dans le cycle de la requête."""
    _ready(fake_state_store, fake_clock)

    client.post(f"/books/{SLUG}/steps/P6/rerun", headers=auth_header(OWNER))

    job = fake_state_store.get_job("job-1")
    assert job is not None
    assert all(entry.started_at is None for entry in job.steps)
    assert all(entry.status is not StepStatus.RUNNING for entry in job.steps)
    book = fake_state_store.get_book(SLUG)
    assert book is not None
    assert book.state is DocumentState.COMPLETED


def test_rerun_refuses_an_unknown_step(
    client: TestClient, fake_state_store: FakeStateStore, fake_clock: FakeClock
) -> None:
    """Vérifie STEP-09, API-05 : une étape inconnue est refusée avec un code d'erreur,
    et rien n'est planifié."""
    _ready(fake_state_store, fake_clock)

    response = client.post(f"/books/{SLUG}/steps/P42/rerun", headers=auth_header(OWNER))

    assert response.status_code == 400, response.text
    assert response.json()["error"]["code"] == "UNKNOWN_STEP"
    for step in ALL_STEPS:
        assert _status(fake_state_store, step) is StepStatus.DONE, step


def test_rerun_requires_the_oneshot_role(
    client: TestClient, fake_state_store: FakeStateStore, fake_clock: FakeClock
) -> None:
    """Vérifie ROLE-10, §12 : la relance exige `oneshot`, et non `tester` comme les
    routes qui ne corrigent que des données — relancer une étape dépense des appels de
    modèle."""
    _ready(fake_state_store, fake_clock, role=Role.TESTER)

    response = client.post(f"/books/{SLUG}/steps/P6/rerun", headers=auth_header(OWNER))

    assert response.status_code == 403, response.text
    assert _status(fake_state_store, "P7") is StepStatus.DONE


def test_a_skipped_dependent_stays_skipped(
    client: TestClient, fake_state_store: FakeStateStore, fake_clock: FakeClock
) -> None:
    """Vérifie STEP-09, SEQ-03 : une étape `skipped` reste `skipped`.

    P4 et P6 d'un article ne sont pas `skipped` parce qu'elles seraient à jour, mais
    parce qu'elles ne s'appliquent pas : les remettre `pending` ferait attendre le
    worker sur une étape qu'il ne doit pas exécuter.
    """
    job = _ready(fake_state_store, fake_clock)
    fake_state_store.save_job(
        job.model_copy(
            update={
                "steps": [
                    entry.model_copy(update={"status": StepStatus.SKIPPED})
                    if entry.step == "P10"
                    else entry
                    for entry in job.steps
                ]
            }
        )
    )

    response = client.post(f"/books/{SLUG}/steps/P6/rerun", headers=auth_header(OWNER))

    assert response.status_code == 202, response.text
    assert "P10" not in response.json()["invalidated"]
    assert _status(fake_state_store, "P10") is StepStatus.SKIPPED
