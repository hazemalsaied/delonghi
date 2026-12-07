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

from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from delonghi.core.models import IngestionJob, JobStep, TocEntry, UnitPrices, UsageRecord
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
