"""Contrat du port `StateStore`, vérifié sur chaque implémentation (ARCH-21, ARCH-30)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from delonghi.core.config import load_config
from delonghi.core.container import build_ports
from delonghi.core.models import (
    AdminDefaults,
    Book,
    DocumentState,
    IngestionJob,
    IngestionRequest,
    JobMode,
    JobStep,
    LlmSchedule,
    RequestStatus,
    ReviewGate,
    Role,
    Sequence,
    StepStatus,
    TranslationProfile,
    User,
)
from delonghi.core.models.jobs import RightsDeclaration
from delonghi.core.orchestrator import Orchestrator
from delonghi.core.ports import StateStore
from delonghi.core.steps import StepResult
from tests.fakes import fake_registry

NOW = datetime(2026, 1, 5, 12, 0, tzinfo=UTC)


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


def test_book_create_get_update(state_store: StateStore) -> None:
    """Vérifie GEN-10, ARCH-21 : création, lecture et mise à jour d'un document."""
    book = _book("le-petit-prince-a71c0e94")
    state_store.save_book(book)
    assert state_store.get_book(book.slug) == book

    updated = book.model_copy(
        update={"state": DocumentState.AWAITING_VALIDATION, "languages": ["fra"], "page_count": 96}
    )
    state_store.save_book(updated)

    assert state_store.get_book(book.slug) == updated
    assert len(state_store.list_books()) == 1


def test_missing_entities_are_none(state_store: StateStore) -> None:
    """Vérifie ARCH-21 : une entité absente est lue comme `None`."""
    assert state_store.get_book("absent-doc-00000000") is None
    assert state_store.get_job("absent") is None
    assert state_store.get_request("absent") is None
    assert state_store.get_user("absent") is None


def test_books_filtered_by_state_and_owner(state_store: StateStore) -> None:
    """Vérifie GEN-10 : les documents se filtrent par état et par propriétaire, dans un ordre stable."""
    state_store.save_book(_book("b-doc-00000001", "u1", DocumentState.COMPLETED))
    state_store.save_book(_book("a-doc-00000002", "u1", DocumentState.AWAITING_VALIDATION))
    state_store.save_book(_book("c-doc-00000003", "u2", DocumentState.AWAITING_VALIDATION))

    assert [b.slug for b in state_store.list_books()] == [
        "a-doc-00000002",
        "b-doc-00000001",
        "c-doc-00000003",
    ]
    assert [b.slug for b in state_store.list_books(state=DocumentState.AWAITING_VALIDATION)] == [
        "a-doc-00000002",
        "c-doc-00000003",
    ]
    assert [
        b.slug
        for b in state_store.list_books(state=DocumentState.AWAITING_VALIDATION, owner_id="u1")
    ] == ["a-doc-00000002"]


def test_job_with_steps_round_trip_and_update(state_store: StateStore) -> None:
    """Vérifie GEN-10 : un job et ses étapes sont créés, mis à jour et relus."""
    job = _job("job-1", "le-petit-prince-a71c0e94")
    state_store.save_job(job)
    assert state_store.get_job("job-1") == job

    steps = [s.model_copy() for s in job.steps]
    steps[0] = steps[0].model_copy(update={"status": StepStatus.DONE, "ended_at": NOW})
    running = job.model_copy(update={"status": StepStatus.RUNNING, "steps": steps})
    state_store.save_job(running)

    stored = state_store.get_job("job-1")
    assert stored == running
    assert stored is not None
    assert stored.steps[0].status is StepStatus.DONE


@dataclass
class _NoopStep:
    """Étape factice sans dépendance : elle sert uniquement à faire progresser un job."""

    id: str
    name: str
    depends_on: tuple[str, ...] = ()

    def run(self, ctx: object) -> StepResult:
        return StepResult()


def _advance(state_store: StateStore, job_id: str, steps: list[str]) -> None:
    """Exécute `steps` du job via le noyau, sur **ce** `StateStore`.

    T-056 : le filtre `list_jobs(status=…)` était éprouvé sur des jobs `running`/`done`
    fabriqués à la main, états que le système ne produisait jamais. Les états testés sont
    désormais atteints par exécution réelle des étapes, donc écrits par le noyau lui-même.
    """
    config = load_config()
    registry = fake_registry()
    for name in ("sqlite", "firestore"):
        registry.register("state_store", name, lambda ctx: state_store)
    ports = build_ports(config, registry)
    orchestrator = Orchestrator(
        ports=ports, config=config, steps=[_NoopStep("P0", "p0"), _NoopStep("P1", "p1")]
    )
    orchestrator.run_steps(job_id, steps)


def test_jobs_filtered_by_slug_and_status(state_store: StateStore) -> None:
    """Vérifie GEN-10 : les jobs se filtrent par document et par statut, sur des statuts
    réellement produits par le noyau — `running` pour une séquence commencée, `done` pour une
    séquence terminée (T-056)."""
    state_store.save_job(_job("job-2", "doc-a-00000001"))
    state_store.save_job(_job("job-1", "doc-a-00000001"))
    state_store.save_job(_job("job-3", "doc-b-00000002"))

    _advance(state_store, "job-1", ["P0", "P1"])  # séquence terminée -> done
    _advance(state_store, "job-2", ["P0"])  # séquence commencée -> running
    _advance(state_store, "job-3", ["P0"])

    assert [j.status for j in state_store.list_jobs(slug="doc-a-00000001")] == [
        StepStatus.DONE,
        StepStatus.RUNNING,
    ]
    assert [j.id for j in state_store.list_jobs(slug="doc-a-00000001")] == ["job-1", "job-2"]
    assert [j.id for j in state_store.list_jobs(status=StepStatus.RUNNING)] == ["job-2", "job-3"]
    assert [j.id for j in state_store.list_jobs(status=StepStatus.DONE)] == ["job-1"]
    assert [
        j.id for j in state_store.list_jobs(slug="doc-b-00000002", status=StepStatus.DONE)
    ] == []


def test_requests_filtered_by_status_and_user(state_store: StateStore) -> None:
    """Vérifie ARCH-21 : les demandes d'ingestion se filtrent par statut et par utilisateur."""
    state_store.save_request(_request("r1", "u1"))
    state_store.save_request(_request("r2", "u2"))
    state_store.save_request(_request("r3", "u1", RequestStatus.APPROVED))

    assert [r.id for r in state_store.list_requests(status=RequestStatus.PENDING)] == ["r1", "r2"]
    assert [r.id for r in state_store.list_requests(user_id="u1")] == ["r1", "r3"]
    assert state_store.get_request("r3") == _request("r3", "u1", RequestStatus.APPROVED)


def test_user_round_trip(state_store: StateStore) -> None:
    """Vérifie ARCH-21 : un utilisateur est enregistré puis relu, y compris après changement de rôle."""
    user = User(id="u1", email="tester@example.org", display_name="Testeur", created_at=NOW)
    state_store.save_user(user)
    promoted = user.model_copy(update={"role": Role.ADMIN})
    state_store.save_user(promoted)

    assert state_store.get_user("u1") == promoted


def test_users_listed_sorted_by_id(state_store: StateStore) -> None:
    """Vérifie ARCH-21, ROLE-05 : `list_users` renvoie tous les utilisateurs, triés par id."""
    state_store.save_user(User(id="u2", email="b@example.org", display_name="B", created_at=NOW))
    state_store.save_user(User(id="u1", email="a@example.org", display_name="A", created_at=NOW))

    assert [u.id for u in state_store.list_users()] == ["u1", "u2"]


def _profile(profile_id: str, owner: str, *, shared: bool = False) -> TranslationProfile:
    return TranslationProfile(
        id=profile_id, name=profile_id, owner=owner, shared=shared, model="deepseek-v4-pro"
    )


def test_translation_profile_round_trip_and_update(state_store: StateStore) -> None:
    """Vérifie DATA-11 : un profil de traduction est créé, relu et mis à jour."""
    profile = _profile("p1", "u1")
    state_store.save_translation_profile(profile)
    assert state_store.get_translation_profile("p1") == profile

    updated = profile.model_copy(update={"instructions": "Garder le vouvoiement."})
    state_store.save_translation_profile(updated)

    assert state_store.get_translation_profile("p1") == updated
    assert state_store.get_translation_profile("absent") is None


def test_translation_profiles_filtered_by_owner_and_sorted(state_store: StateStore) -> None:
    """Vérifie DATA-11 : les profils de traduction se filtrent par propriétaire, dans un ordre stable."""
    state_store.save_translation_profile(_profile("p2", "u1"))
    state_store.save_translation_profile(_profile("p1", "u1"))
    state_store.save_translation_profile(_profile("p3", "u2", shared=True))

    assert [p.id for p in state_store.list_translation_profiles()] == ["p1", "p2", "p3"]
    assert [p.id for p in state_store.list_translation_profiles(owner="u1")] == ["p1", "p2"]


def test_translation_profile_deletion_is_idempotent(state_store: StateStore) -> None:
    """Vérifie DATA-11 : supprimer un profil le retire ; supprimer un identifiant absent n'est pas une erreur."""
    state_store.save_translation_profile(_profile("p1", "u1"))

    state_store.delete_translation_profile("p1")
    state_store.delete_translation_profile("p1")

    assert state_store.get_translation_profile("p1") is None
    assert state_store.list_translation_profiles() == []


def test_admin_defaults_absent_then_saved(state_store: StateStore) -> None:
    """Vérifie DATA-13 : les défauts admin sont `None` tant qu'ils n'ont jamais été écrits, puis relus à l'identique."""
    assert state_store.get_admin_defaults() is None

    defaults = AdminDefaults(
        config={"steps": {"export": {"formats": ["json"]}}}, updated_by="root", updated_at=NOW
    )
    state_store.save_admin_defaults(defaults)

    assert state_store.get_admin_defaults() == defaults


def test_admin_defaults_are_a_singleton(state_store: StateStore) -> None:
    """Vérifie DATA-13 : une seconde écriture remplace les défauts admin au lieu d'en créer un second."""
    state_store.save_admin_defaults(AdminDefaults(config={"languages": ["fra"]}, updated_by="a"))
    state_store.save_admin_defaults(AdminDefaults(config={"languages": ["eng"]}, updated_by="b"))

    stored = state_store.get_admin_defaults()
    assert stored is not None
    assert stored.config == {"languages": ["eng"]}
    assert stored.updated_by == "b"
    assert stored.id == "default"


def test_returned_entities_are_detached(state_store: StateStore) -> None:
    """Vérifie ARCH-21 : modifier une entité lue ne modifie pas l'état stocké."""
    state_store.save_book(_book("le-petit-prince-a71c0e94"))
    book = state_store.get_book("le-petit-prince-a71c0e94")
    assert book is not None
    book.languages.append("fra")

    stored = state_store.get_book("le-petit-prince-a71c0e94")
    assert stored is not None
    assert stored.languages == []
