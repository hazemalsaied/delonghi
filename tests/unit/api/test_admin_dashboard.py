"""Vérifie NFR-41, ROLE-05, API-03 : `GET /admin/dashboard` renvoie les
indicateurs agrégés, calculés à la volée depuis `StateStore` et `UsageLedger`.

Indicateurs testés ici (les seuls calculables depuis `Book`, `IngestionJob` et
`UsageRecord`) : documents par statut, coût par mois, par modèle et par document,
durée par étape, taux d'erreur, pages traitées et proportion d'entrées de TDM
corrigées manuellement. La proportion de pages en repli vision n'est pas testée :
aucune donnée du modèle actuel ne dit quelles pages sont passées par le repli
vision (voir le compte rendu du ticket).

Conventions retenues pour l'implémentation (route non encore écrite) : réponse 200,
clés `documents_by_status`, `cost_by_month`, `cost_by_model`, `cost_by_document`,
`duration_by_step` (secondes cumulées), `error_rate` (étapes `failed` sur étapes
terminées), `pages_processed` (somme des `page_count` des documents),
`manual_toc_ratio` (entrées de TDM de provenance `manual` sur le total).
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import cast

import pytest
from fastapi.testclient import TestClient

from delonghi.core import paths
from delonghi.core.artifacts import write_jsonl
from delonghi.core.models import (
    AdminDefaults,
    IngestionJob,
    JobStep,
    PageText,
    TocEntry,
    UnitPrices,
    UsageRecord,
)
from delonghi.core.models.enums import (
    CallStatus,
    DocumentState,
    JobMode,
    LlmSchedule,
    PricingWindow,
    ReviewGate,
    Role,
    Sequence,
    StepStatus,
)
from delonghi.core.models.provenance import Provenance
from delonghi.core.ports import Storage
from delonghi.core.usage import aggregate
from tests.fakes import FakeClock, FakeStateStore, FakeUsageLedger
from tests.unit.api.conftest import auth_header, register_book, register_user

JANUARY = datetime(2026, 1, 10, 9, 0, tzinfo=UTC)
FEBRUARY = datetime(2026, 2, 3, 9, 0, tzinfo=UTC)


def _record(
    slug: str, *, model: str, cost: float, moment: datetime, pages: int | None = None
) -> UsageRecord:
    return UsageRecord(
        slug=slug,
        version=1,
        step="P9",
        provider="deepseek",
        model=model,
        input_tokens=100,
        cached_input_tokens=0,
        output_tokens=50,
        pages=pages,
        pricing_window=PricingWindow.OFF_PEAK,
        unit_prices=UnitPrices(input=1.0, output=2.0),
        cost_usd=cost,
        latency_ms=1200,
        status=CallStatus.OK,
        timestamp=moment,
    )


def _toc_entry(identifier: str, source: Provenance) -> TocEntry:
    return TocEntry(id=identifier, title=identifier, level=1, source=source)


def _dataset(
    fake_state_store: FakeStateStore,
    fake_usage_ledger: FakeUsageLedger,
    fake_clock: FakeClock,
) -> None:
    register_book(
        fake_state_store,
        "premier-11111111",
        "owner-1",
        state=DocumentState.AWAITING_VALIDATION,
        page_count=120,
        toc=[
            _toc_entry("t1", Provenance.EXTRACTED),
            _toc_entry("t2", Provenance.MANUAL),
            _toc_entry("t3", Provenance.EXTRACTED),
        ],
    )
    register_book(
        fake_state_store,
        "second-22222222",
        "owner-2",
        state=DocumentState.COMPLETED,
        page_count=80,
        toc=[_toc_entry("t1", Provenance.MANUAL)],
    )
    register_book(
        fake_state_store,
        "troisieme-33333333",
        "owner-2",
        state=DocumentState.COMPLETED,
        page_count=0,
    )

    fake_state_store.save_job(
        IngestionJob(
            id="job-1",
            slug="premier-11111111",
            version=1,
            user_id="owner-1",
            mode=JobMode.ONESHOT,
            llm_schedule=LlmSchedule.NOW,
            review_gate=ReviewGate.REQUIRED,
            status=StepStatus.FAILED,
            sequence=Sequence.A,
            steps=[
                JobStep(
                    step="P1",
                    status=StepStatus.DONE,
                    started_at=JANUARY,
                    ended_at=JANUARY.replace(minute=0, second=30),
                ),
                JobStep(
                    step="P5",
                    status=StepStatus.DONE,
                    started_at=JANUARY,
                    ended_at=JANUARY.replace(minute=2),
                ),
                JobStep(
                    step="P6",
                    status=StepStatus.FAILED,
                    started_at=JANUARY,
                    ended_at=JANUARY.replace(minute=0, second=10),
                ),
                JobStep(step="P9", status=StepStatus.PENDING),
            ],
            created_at=fake_clock.now(),
        )
    )

    for record in (
        _record("premier-11111111", model="deepseek-v4-pro", cost=0.10, moment=JANUARY, pages=5),
        _record("premier-11111111", model="deepseek-v4-flash", cost=0.02, moment=JANUARY),
        _record("second-22222222", model="deepseek-v4-pro", cost=0.30, moment=FEBRUARY),
    ):
        fake_usage_ledger.record(record)


def test_dashboard_returns_documents_by_status(
    client: TestClient,
    fake_state_store: FakeStateStore,
    fake_usage_ledger: FakeUsageLedger,
    fake_clock: FakeClock,
) -> None:
    """Vérifie NFR-41 : le tableau de bord présente le nombre de documents par statut."""
    register_user(fake_state_store, "root", Role.ADMIN)
    _dataset(fake_state_store, fake_usage_ledger, fake_clock)

    response = client.get("/admin/dashboard", headers=auth_header("root"))

    assert response.status_code == 200, response.text
    assert response.json()["documents_by_status"] == {
        "awaiting_validation": 1,
        "completed": 2,
    }


def test_dashboard_returns_cost_by_month_and_by_model(
    client: TestClient,
    fake_state_store: FakeStateStore,
    fake_usage_ledger: FakeUsageLedger,
    fake_clock: FakeClock,
) -> None:
    """Vérifie NFR-41, USE-05 : le coût est agrégé par mois et par modèle depuis les enregistrements du registre de consommation."""
    register_user(fake_state_store, "root", Role.ADMIN)
    _dataset(fake_state_store, fake_usage_ledger, fake_clock)

    body = client.get("/admin/dashboard", headers=auth_header("root")).json()

    records = fake_usage_ledger.list_records()
    expected_month = {key: totals.cost_usd for key, totals in aggregate(records, "month").items()}
    expected_model = {key: totals.cost_usd for key, totals in aggregate(records, "model").items()}
    assert body["cost_by_month"] == pytest.approx(expected_month)
    assert body["cost_by_model"] == pytest.approx(expected_model)
    assert body["cost_by_month"]["2026-01"] == pytest.approx(0.12)
    assert body["cost_by_model"]["deepseek/deepseek-v4-pro"] == pytest.approx(0.40)


def test_dashboard_returns_cost_by_document(
    client: TestClient,
    fake_state_store: FakeStateStore,
    fake_usage_ledger: FakeUsageLedger,
    fake_clock: FakeClock,
) -> None:
    """Vérifie NFR-41, USE-05 : le coût est aussi agrégé par document."""
    register_user(fake_state_store, "root", Role.ADMIN)
    _dataset(fake_state_store, fake_usage_ledger, fake_clock)

    body = client.get("/admin/dashboard", headers=auth_header("root")).json()

    assert body["cost_by_document"]["premier-11111111"] == pytest.approx(0.12)
    assert body["cost_by_document"]["second-22222222"] == pytest.approx(0.30)


def test_dashboard_returns_duration_by_step(
    client: TestClient,
    fake_state_store: FakeStateStore,
    fake_usage_ledger: FakeUsageLedger,
    fake_clock: FakeClock,
) -> None:
    """Vérifie NFR-41 : la durée par étape est calculée depuis `started_at` et `ended_at` des `JobStep` ; une étape non commencée n'y figure pas."""
    register_user(fake_state_store, "root", Role.ADMIN)
    _dataset(fake_state_store, fake_usage_ledger, fake_clock)

    durations = client.get("/admin/dashboard", headers=auth_header("root")).json()[
        "duration_by_step"
    ]

    assert durations["P1"] == pytest.approx(30.0)
    assert durations["P5"] == pytest.approx(120.0)
    assert durations["P6"] == pytest.approx(10.0)
    assert "P9" not in durations


def test_dashboard_returns_the_error_rate(
    client: TestClient,
    fake_state_store: FakeStateStore,
    fake_usage_ledger: FakeUsageLedger,
    fake_clock: FakeClock,
) -> None:
    """Vérifie NFR-41 : le taux d'erreur est la proportion d'étapes `failed` parmi les étapes terminées (`done` + `failed`)."""
    register_user(fake_state_store, "root", Role.ADMIN)
    _dataset(fake_state_store, fake_usage_ledger, fake_clock)

    body = client.get("/admin/dashboard", headers=auth_header("root")).json()

    assert body["error_rate"] == pytest.approx(1 / 3)


def test_dashboard_returns_pages_processed(
    client: TestClient,
    fake_state_store: FakeStateStore,
    fake_usage_ledger: FakeUsageLedger,
    fake_clock: FakeClock,
) -> None:
    """Vérifie NFR-41 : le nombre de pages traitées est la somme des `page_count` des documents."""
    register_user(fake_state_store, "root", Role.ADMIN)
    _dataset(fake_state_store, fake_usage_ledger, fake_clock)

    body = client.get("/admin/dashboard", headers=auth_header("root")).json()

    assert body["pages_processed"] == 200


def test_dashboard_returns_the_manual_toc_ratio(
    client: TestClient,
    fake_state_store: FakeStateStore,
    fake_usage_ledger: FakeUsageLedger,
    fake_clock: FakeClock,
) -> None:
    """Vérifie NFR-41 : la proportion d'entrées de TDM corrigées manuellement est calculée sur la provenance `manual` des `TocEntry`."""
    register_user(fake_state_store, "root", Role.ADMIN)
    _dataset(fake_state_store, fake_usage_ledger, fake_clock)

    body = client.get("/admin/dashboard", headers=auth_header("root")).json()

    assert body["manual_toc_ratio"] == pytest.approx(0.5)


def test_dashboard_is_empty_without_data(
    client: TestClient, fake_state_store: FakeStateStore
) -> None:
    """Vérifie NFR-41 : sans aucun document ni enregistrement, le tableau de bord répond avec des indicateurs vides ou nuls (jamais une division par zéro)."""
    register_user(fake_state_store, "root", Role.ADMIN)

    response = client.get("/admin/dashboard", headers=auth_header("root"))

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["documents_by_status"] == {}
    assert body["cost_by_month"] == {}
    assert body["pages_processed"] == 0
    assert body["error_rate"] == 0.0
    assert body["manual_toc_ratio"] == 0.0


@pytest.mark.parametrize("role", [Role.TESTER, Role.ONESHOT, Role.BATCH])
def test_dashboard_requires_admin(
    client: TestClient, fake_state_store: FakeStateStore, role: Role
) -> None:
    """Vérifie ROLE-05, API-03 : le tableau de bord est réservé à l'`admin`."""
    register_user(fake_state_store, "caller", role)

    response = client.get("/admin/dashboard", headers=auth_header("caller"))

    assert response.status_code == 403, response.text


def test_dashboard_returns_the_number_of_timed_runs_per_step(
    client: TestClient,
    fake_state_store: FakeStateStore,
    fake_usage_ledger: FakeUsageLedger,
    fake_clock: FakeClock,
) -> None:
    """Vérifie NFR-41 : `runs_by_step` compte les exécutions chronométrées, pour qu'une durée
    moyenne par étape soit reconstituable à partir de `duration_by_step` (qui est un cumul)."""
    register_user(fake_state_store, "root", Role.ADMIN)
    _dataset(fake_state_store, fake_usage_ledger, fake_clock)

    body = client.get("/admin/dashboard", headers=auth_header("root")).json()

    assert body["runs_by_step"] == {"P1": 1, "P5": 1, "P6": 1}
    assert "P9" not in body["runs_by_step"]


# --- SEQ-11 : documents en attente de validation depuis trop longtemps ------------------------
#
# Convention retenue pour l'implémentation : le tableau de bord porte un champ
# `stale_awaiting_validation: list[str]`, la liste des `slug` des documents à l'état
# `awaiting_validation` depuis plus de `review.stale_after_days` (configuration effective,
# `AdminDefaults` inclus). Le délai est celui écoulé depuis la fin de la dernière étape de
# séquence A du document, comme le calcule déjà le noyau
# (`delonghi.core.review.stale_documents`, qui sert aussi à `delonghi review`) : la route
# DOIT l'appeler et ne pas recalculer le seuil, sous peine de divergence avec le CLI.

AWAITING_SINCE = datetime(2026, 1, 10, 9, 0, tzinfo=UTC)
"""Fin de la dernière étape de séquence A des documents en attente de ces tests."""


def _awaiting_document(
    fake_state_store: FakeStateStore,
    slug: str,
    *,
    state: DocumentState = DocumentState.AWAITING_VALIDATION,
    last_analysis_step_end: datetime = AWAITING_SINCE,
) -> None:
    """Un document dans `state`, dont la dernière étape de séquence A (`P8`) s'est terminée
    à `last_analysis_step_end` : c'est de cette date que part le délai de SEQ-11."""
    register_book(fake_state_store, slug, "owner-1", state=state, page_count=10)
    fake_state_store.save_job(
        IngestionJob(
            id=f"job-{slug}",
            slug=slug,
            version=1,
            user_id="owner-1",
            mode=JobMode.ONESHOT,
            llm_schedule=LlmSchedule.NOW,
            review_gate=ReviewGate.REQUIRED,
            status=StepStatus.DONE,
            sequence=Sequence.A,
            steps=[
                JobStep(
                    step="P8",
                    status=StepStatus.DONE,
                    started_at=last_analysis_step_end,
                    ended_at=last_analysis_step_end,
                )
            ],
            created_at=last_analysis_step_end,
        )
    )


def _stale(client: TestClient) -> list[str]:
    response = client.get("/admin/dashboard", headers=auth_header("root"))
    assert response.status_code == 200, response.text
    return response.json()["stale_awaiting_validation"]


def test_dashboard_flags_a_document_awaiting_validation_for_too_long(
    client: TestClient, fake_state_store: FakeStateStore, fake_clock: FakeClock
) -> None:
    """Vérifie SEQ-11, NFR-41 : un document à l'état `awaiting_validation` depuis plus de
    `review.stale_after_days` (30 jours par défaut) est signalé dans le tableau de bord,
    par son `slug`."""
    register_user(fake_state_store, "root", Role.ADMIN)
    _awaiting_document(fake_state_store, "trop-vieux-11111111")
    fake_clock.set(AWAITING_SINCE + timedelta(days=31))

    assert _stale(client) == ["trop-vieux-11111111"]


@pytest.mark.parametrize("days", [1, 29, 30])
def test_dashboard_does_not_flag_a_document_awaiting_validation_for_less_long(
    client: TestClient, fake_state_store: FakeStateStore, fake_clock: FakeClock, days: int
) -> None:
    """Vérifie SEQ-11, NFR-41 : un document en attente depuis moins de `stale_after_days`
    n'est pas signalé ; la borne est stricte, exactement 30 jours d'attente ne signale pas."""
    register_user(fake_state_store, "root", Role.ADMIN)
    _awaiting_document(fake_state_store, "encore-frais-22222222")
    fake_clock.set(AWAITING_SINCE + timedelta(days=days))

    assert _stale(client) == []


@pytest.mark.parametrize(
    "state",
    [
        DocumentState.COMPLETED,
        DocumentState.ANALYSIS_PENDING,
        DocumentState.GENERATION_SCHEDULED,
        DocumentState.FAILED,
    ],
)
def test_dashboard_never_flags_a_document_in_another_state(
    client: TestClient,
    fake_state_store: FakeStateStore,
    fake_clock: FakeClock,
    state: DocumentState,
) -> None:
    """Vérifie SEQ-11, NFR-41 : seul l'état `awaiting_validation` est signalé ; un document
    dans un autre état ne l'est jamais, même si sa dernière étape de séquence A est
    bien plus ancienne que `stale_after_days`."""
    register_user(fake_state_store, "root", Role.ADMIN)
    _awaiting_document(fake_state_store, "autre-etat-33333333", state=state)
    fake_clock.set(AWAITING_SINCE + timedelta(days=400))

    assert _stale(client) == []


def test_dashboard_takes_the_stale_threshold_from_the_configuration(
    client: TestClient, fake_state_store: FakeStateStore, fake_clock: FakeClock
) -> None:
    """Vérifie SEQ-11, NFR-41, DATA-13 : le seuil vient de `review.stale_after_days` de la
    configuration effective, jamais d'une valeur écrite en dur dans la route : le même
    document, en attente depuis 10 jours, n'est pas signalé avec le défaut (30 jours) puis
    l'est dès qu'un `AdminDefaults` abaisse le seuil à 5 jours."""
    register_user(fake_state_store, "root", Role.ADMIN)
    _awaiting_document(fake_state_store, "seuil-44444444")
    fake_clock.set(AWAITING_SINCE + timedelta(days=10))

    assert _stale(client) == []

    fake_state_store.save_admin_defaults(
        AdminDefaults(config={"review": {"stale_after_days": 5}}, updated_by="root")
    )

    assert _stale(client) == ["seuil-44444444"]


@pytest.mark.parametrize("role", [Role.TESTER, Role.ONESHOT, Role.BATCH])
def test_stale_documents_are_only_visible_to_an_admin(
    client: TestClient, fake_state_store: FakeStateStore, fake_clock: FakeClock, role: Role
) -> None:
    """Vérifie SEQ-11, NFR-41, ROLE-05 : le signalement passant par le tableau de bord, il
    reste réservé à l'`admin` ; un autre rôle reçoit 403 même si un document est en
    souffrance."""
    register_user(fake_state_store, "caller", role)
    _awaiting_document(fake_state_store, "trop-vieux-55555555")
    fake_clock.set(AWAITING_SINCE + timedelta(days=90))

    response = client.get("/admin/dashboard", headers=auth_header("caller"))

    assert response.status_code == 403, response.text


# --- NFR-41 : proportion de pages en repli vision ------------------------------------------------
#
# Cet indicateur de NFR-41 a longtemps été déclaré incalculable, à tort : `PageText`
# porte `ocr_fallback` (P5-11) et P5 écrit ce drapeau page par page dans
# `runs/{slug}/v{n}/05_extract/pages.jsonl`. Le numérateur et le dénominateur sont donc
# tous deux lisibles par le port `Storage`, que l'API injecte déjà — et c'est le même
# fichier que `core.review.review_summary` relit pour les pages à faible confiance.
#
# Convention retenue : `vision_fallback_ratio: float`, la part des pages **extraites**
# (celles que P5 a écrites) qui ont été retraitées par le `VisionProvider`. Le
# dénominateur est le nombre de pages extraites et non `Book.page_count` : un document
# dont P5 n'a pas tourné n'a aucune page extraite, et le compter au dénominateur
# ferait baisser la proportion à mesure que des documents entrent dans la file.


def _extracted(
    fake_storage: object, slug: str, *, version: int = 1, fallback: int = 0, total: int = 0
) -> None:
    """Écrit le `pages.jsonl` de P5 : `fallback` pages retraitées par vision sur `total`."""
    pages = [
        PageText(
            index=index,
            text=f"page {index}",
            engine="text_layer" if index > fallback else "vision:gemini",
            confidence=0.9,
            ocr_fallback=index <= fallback,
        )
        for index in range(1, total + 1)
    ]
    write_jsonl(
        cast(Storage, fake_storage), paths.step_file(slug, version, "P5", "pages.jsonl"), pages
    )


def _ratio(client: TestClient) -> float:
    response = client.get("/admin/dashboard", headers=auth_header("root"))
    assert response.status_code == 200, response.text
    value = response.json()["vision_fallback_ratio"]
    assert isinstance(value, (int, float))
    return float(value)


def test_dashboard_reports_the_share_of_pages_extracted_by_the_vision_fallback(
    client: TestClient, fake_state_store: FakeStateStore, fake_storage: object
) -> None:
    """Vérifie NFR-41 : le tableau de bord présente la proportion de pages en repli vision,
    lue sur le drapeau `ocr_fallback` que P5 écrit page par page (P5-11)."""
    register_user(fake_state_store, "root", Role.ADMIN)
    register_book(fake_state_store, "repli-11111111", "owner-1", page_count=4)
    _extracted(fake_storage, "repli-11111111", fallback=1, total=4)

    assert _ratio(client) == pytest.approx(0.25)


def test_dashboard_counts_the_vision_fallback_over_every_document(
    client: TestClient, fake_state_store: FakeStateStore, fake_storage: object
) -> None:
    """Vérifie NFR-41 : la proportion est globale, et non la moyenne des proportions par
    document — sinon un document d'une page entièrement reprise par vision pèserait autant
    qu'un livre de mille pages."""
    register_user(fake_state_store, "root", Role.ADMIN)
    register_book(fake_state_store, "petit-22222222", "owner-1", page_count=1)
    register_book(fake_state_store, "gros-33333333", "owner-1", page_count=9)
    _extracted(fake_storage, "petit-22222222", fallback=1, total=1)
    _extracted(fake_storage, "gros-33333333", fallback=0, total=9)

    assert _ratio(client) == pytest.approx(0.1)


def test_dashboard_reads_the_pages_of_the_current_version(
    client: TestClient, fake_state_store: FakeStateStore, fake_storage: object
) -> None:
    """Vérifie NFR-41, NAM-12 : les pages lues sont celles de la version courante du
    document ; une réingestion crée une version, et compter l'ancienne décrirait une
    extraction qui n'est plus celle du document."""
    register_user(fake_state_store, "root", Role.ADMIN)
    register_book(fake_state_store, "versions-44444444", "owner-1", page_count=2, current_version=2)
    _extracted(fake_storage, "versions-44444444", version=1, fallback=2, total=2)
    _extracted(fake_storage, "versions-44444444", version=2, fallback=0, total=2)

    assert _ratio(client) == pytest.approx(0.0)


def test_dashboard_ignores_a_document_whose_pages_are_not_extracted_yet(
    client: TestClient, fake_state_store: FakeStateStore, fake_storage: object
) -> None:
    """Vérifie NFR-41 : un document dont P5 n'a pas tourné ne compte ni au numérateur ni au
    dénominateur. Le compter au dénominateur ferait baisser la proportion à chaque dépôt,
    comme si le repli vision reculait."""
    register_user(fake_state_store, "root", Role.ADMIN)
    register_book(fake_state_store, "extrait-55555555", "owner-1", page_count=2)
    register_book(fake_state_store, "en-attente-66666666", "owner-1", page_count=98)
    _extracted(fake_storage, "extrait-55555555", fallback=1, total=2)

    assert _ratio(client) == pytest.approx(0.5)


def test_dashboard_reports_zero_vision_fallback_without_any_extracted_page(
    client: TestClient, fake_state_store: FakeStateStore
) -> None:
    """Vérifie NFR-41 : sans aucune page extraite, la proportion vaut 0 et la route répond
    quand même — un tableau de bord qui tombe sur une plateforme vide est inutilisable le
    jour de l'installation."""
    register_user(fake_state_store, "root", Role.ADMIN)

    assert _ratio(client) == pytest.approx(0.0)


# --- robustesse du tableau de bord ---------------------------------------------------------------


def test_the_dashboard_survives_an_invalid_admin_default_threshold(
    client: TestClient, fake_state_store: FakeStateStore, fake_clock: FakeClock
) -> None:
    """Vérifie NFR-41, SEQ-11 : un `AdminDefaults` invalide ne fait pas tomber le tableau de
    bord. Les sept autres indicateurs disparaîtraient avec le seuil, précisément sur l'écran
    où un `admin` vient diagnostiquer ; le signalement repart donc du délai par défaut."""
    register_user(fake_state_store, "root", Role.ADMIN)
    _awaiting_document(fake_state_store, "trop-vieux-77777777")
    fake_clock.set(AWAITING_SINCE + timedelta(days=31))
    fake_state_store.save_admin_defaults(
        AdminDefaults(config={"review": {"stale_after_days": -3}}, updated_by="root")
    )

    response = client.get("/admin/dashboard", headers=auth_header("root"))

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["stale_awaiting_validation"] == ["trop-vieux-77777777"]
    assert body["pages_processed"] == 10


def test_the_stale_documents_are_listed_with_the_longest_wait_first(
    client: TestClient, fake_state_store: FakeStateStore, fake_clock: FakeClock
) -> None:
    """Vérifie SEQ-11 : les documents signalés sont listés de la plus longue attente à la
    plus courte — c'est l'ordre dans lequel un humain les reprend, et un ordre instable
    ferait changer la liste d'un rechargement à l'autre."""
    register_user(fake_state_store, "root", Role.ADMIN)
    _awaiting_document(fake_state_store, "recent-88888888", last_analysis_step_end=AWAITING_SINCE)
    _awaiting_document(
        fake_state_store,
        "ancien-99999999",
        last_analysis_step_end=AWAITING_SINCE - timedelta(days=100),
    )
    fake_clock.set(AWAITING_SINCE + timedelta(days=31))

    assert _stale(client) == ["ancien-99999999", "recent-88888888"]
