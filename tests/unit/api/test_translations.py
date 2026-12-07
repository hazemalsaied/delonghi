"""Vérifie ARCH-06, ARCH-40, ROLE-13, API-03 : la lecture des traductions et la
demande de traduction des résumés d'un nœud, qui planifie P11 sans l'exécuter.

Conventions retenues pour l'implémentation (routes non encore écrites) :
- `POST /books/{slug}/translations` répond 202 (traitement différé au worker) avec
  `{"job_id": str, "step": "P11", "scheduled_for": str}`.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from delonghi.core.models import (
    GeneratedBy,
    IngestionJob,
    JobStep,
    Translation,
    TranslationProfile,
)
from delonghi.core.models.enums import (
    DocumentState,
    JobMode,
    LlmSchedule,
    ReviewGate,
    Role,
    Sequence,
    StepStatus,
    TranslationTargetType,
)
from delonghi.core.steps import SEQUENCE_B
from tests.fakes import FakeClock, FakeEventPublisher, FakeStateStore
from tests.unit.api.conftest import auth_header, register_book, register_user

SLUG = "livre-11111111"
RUNNING_OR_FINISHED = {StepStatus.RUNNING, StepStatus.DONE, StepStatus.FAILED}


def _translation(identifier: str, target_lang: str) -> Translation:
    return Translation(
        id=identifier,
        target_type=TranslationTargetType.SUMMARY,
        target_id="u1",
        source_lang="fra",
        target_lang=target_lang,
        text="texte",
        profile_id="default",
        generated_by=GeneratedBy(provider="deepseek", model="deepseek-v4-pro", prompt_version="1"),
    )


def _book_with_translations(fake_state_store: FakeStateStore, *, owner: str) -> None:
    register_book(
        fake_state_store,
        SLUG,
        owner,
        state=DocumentState.COMPLETED,
        translations=[
            _translation("tr-eng", "eng"),
            _translation("tr-ara", "ara"),
            _translation("tr-eng-2", "eng"),
        ],
    )


def test_get_translations_filters_by_target_language(
    client: TestClient, fake_state_store: FakeStateStore
) -> None:
    """Vérifie API-03 : `GET /books/{slug}/translations?lang=` ne renvoie que les traductions de la langue cible demandée."""
    register_user(fake_state_store, "owner-1")
    _book_with_translations(fake_state_store, owner="owner-1")

    response = client.get(
        f"/books/{SLUG}/translations", params={"lang": "eng"}, headers=auth_header("owner-1")
    )

    assert response.status_code == 200, response.text
    assert [item["id"] for item in response.json()] == ["tr-eng", "tr-eng-2"]


def test_get_translations_without_lang_returns_every_translation(
    client: TestClient, fake_state_store: FakeStateStore
) -> None:
    """Vérifie API-03 : sans paramètre `lang`, toutes les traductions du document sont renvoyées."""
    register_user(fake_state_store, "owner-1")
    _book_with_translations(fake_state_store, owner="owner-1")

    response = client.get(f"/books/{SLUG}/translations", headers=auth_header("owner-1"))

    assert response.status_code == 200, response.text
    assert {item["id"] for item in response.json()} == {"tr-eng", "tr-ara", "tr-eng-2"}


def test_get_translations_of_another_users_document_is_not_found(
    client: TestClient, fake_state_store: FakeStateStore
) -> None:
    """Vérifie ROLE-13 : les traductions d'un document d'un autre utilisateur sont introuvables (404)."""
    register_user(fake_state_store, "owner-1")
    register_user(fake_state_store, "owner-2")
    _book_with_translations(fake_state_store, owner="owner-2")

    response = client.get(f"/books/{SLUG}/translations", headers=auth_header("owner-1"))

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "DOCUMENT_NOT_FOUND"


def _ready_for_translation(
    fake_state_store: FakeStateStore, fake_clock: FakeClock, *, owner: str
) -> None:
    _book_with_translations(fake_state_store, owner=owner)
    fake_state_store.save_job(
        IngestionJob(
            id="job-1",
            slug=SLUG,
            version=1,
            user_id=owner,
            mode=JobMode.ONESHOT,
            llm_schedule=LlmSchedule.NOW,
            review_gate=ReviewGate.REQUIRED,
            status=StepStatus.DONE,
            sequence=Sequence.B,
            steps=[JobStep(step=step, status=StepStatus.DONE) for step in SEQUENCE_B],
            created_at=fake_clock.now(),
        )
    )
    fake_state_store.save_translation_profile(
        TranslationProfile(id="profil-1", name="profil", owner=owner, model="strong")
    )


def test_post_translation_schedules_p11_without_running_it(
    client: TestClient, fake_state_store: FakeStateStore, fake_clock: FakeClock
) -> None:
    """Vérifie ARCH-06 : la route ne traduit pas dans le cycle de la requête ; elle planifie l'étape P11 du job à maintenant."""
    register_user(fake_state_store, "owner-1", Role.ONESHOT)
    _ready_for_translation(fake_state_store, fake_clock, owner="owner-1")

    response = client.post(
        f"/books/{SLUG}/translations",
        json={"node_id": "n1", "target_lang": "eng", "profile_id": "profil-1"},
        headers=auth_header("owner-1"),
    )

    assert response.status_code == 202, response.text
    job = fake_state_store.get_job("job-1")
    assert job is not None
    p11 = next(entry for entry in job.steps if entry.step == "P11")
    assert p11.status is StepStatus.SCHEDULED
    assert p11.scheduled_for == fake_clock.now()
    assert p11.started_at is None
    book = fake_state_store.get_book(SLUG)
    assert book is not None
    assert [item.id for item in book.translations] == ["tr-eng", "tr-ara", "tr-eng-2"]


def test_post_translation_publishes_generation_requested(
    client: TestClient,
    fake_state_store: FakeStateStore,
    fake_clock: FakeClock,
    fake_event_publisher: FakeEventPublisher,
) -> None:
    """Vérifie ARCH-40, ARCH-44, EVT-01 : la demande de traduction publie `generation.requested`, que le worker de la séquence B reprendra."""
    register_user(fake_state_store, "owner-1", Role.ONESHOT)
    _ready_for_translation(fake_state_store, fake_clock, owner="owner-1")

    client.post(
        f"/books/{SLUG}/translations",
        json={"node_id": "n1", "target_lang": "eng"},
        headers=auth_header("owner-1"),
    )

    assert [event.event for event in fake_event_publisher.events] == ["generation.requested"]
    event = fake_event_publisher.events[0]
    assert event.slug == SLUG
    assert event.payload["job_id"] == "job-1"


@pytest.mark.parametrize(
    "role,expected",
    [(Role.TESTER, 403), (Role.ONESHOT, 202), (Role.BATCH, 202), (Role.ADMIN, 202)],
)
def test_post_translation_requires_oneshot(
    client: TestClient,
    fake_state_store: FakeStateStore,
    fake_clock: FakeClock,
    role: Role,
    expected: int,
) -> None:
    """Vérifie API-03 : lancer la traduction des résumés d'un nœud est réservé aux rôles `oneshot` et au-delà (§3.2)."""
    register_user(fake_state_store, "caller", role)
    _ready_for_translation(fake_state_store, fake_clock, owner="caller")

    response = client.post(
        f"/books/{SLUG}/translations",
        json={"node_id": "n1", "target_lang": "eng"},
        headers=auth_header("caller"),
    )

    assert response.status_code == expected, response.text


def test_post_translation_on_another_users_document_is_not_found(
    client: TestClient,
    fake_state_store: FakeStateStore,
    fake_clock: FakeClock,
    fake_event_publisher: FakeEventPublisher,
) -> None:
    """Vérifie ROLE-13 : demander une traduction sur le document d'un autre utilisateur est refusé (404) et ne planifie rien."""
    register_user(fake_state_store, "caller", Role.ONESHOT)
    register_user(fake_state_store, "owner-2")
    _ready_for_translation(fake_state_store, fake_clock, owner="owner-2")

    response = client.post(
        f"/books/{SLUG}/translations",
        json={"node_id": "n1", "target_lang": "eng"},
        headers=auth_header("caller"),
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "DOCUMENT_NOT_FOUND"
    assert fake_event_publisher.events == []
    job = fake_state_store.get_job("job-1")
    assert job is not None
    assert all(entry.status is StepStatus.DONE for entry in job.steps)


def test_post_translation_publishes_the_section_15_payload(
    client: TestClient,
    fake_state_store: FakeStateStore,
    fake_clock: FakeClock,
    fake_event_publisher: FakeEventPublisher,
) -> None:
    """Vérifie EVT-01 : `generation.requested` porte toujours les champs du §15
    (`job_id`, `llm_schedule`, `scheduled_for`), quelle que soit la route qui le publie."""
    register_user(fake_state_store, "owner-1", Role.ONESHOT)
    _ready_for_translation(fake_state_store, fake_clock, owner="owner-1")

    client.post(
        f"/books/{SLUG}/translations",
        json={"node_id": "n1", "target_lang": "eng"},
        headers=auth_header("owner-1"),
    )

    payload = fake_event_publisher.events[0].payload
    assert {"job_id", "llm_schedule", "scheduled_for"} <= set(payload)
    assert payload["scheduled_for"] == fake_clock.now().isoformat()
