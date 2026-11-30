"""Tests de la grille tarifaire, du registre de consommation et des quotas (§8, SCH-01, SCH-02)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from delonghi.core import paths
from delonghi.core.errors import PriceUnknownError, QuotaExceededError
from delonghi.core.model_calls import ModelCallRecorder
from delonghi.core.models import (
    Book,
    CallStatus,
    PricingWindow,
    Quotas,
    Role,
    UsageRecord,
    User,
)
from delonghi.core.models.usage import UnitPrices
from delonghi.core.ports import CallContext, ChatMessage, LLMRequest, TokenUsage
from delonghi.core.pricing import (
    PricingGrid,
    compute_pricing,
    is_peak,
    load_pricing,
    next_off_peak_start,
    pricing_function,
    pricing_window,
)
from delonghi.core.usage import (
    JsonlMirrorLedger,
    QuotaGuard,
    aggregate,
    effective_quotas,
    summarize,
)
from tests.fakes import (
    FakeClock,
    FakeLLMProvider,
    FakeStateStore,
    FakeStorage,
    FakeTracer,
    FakeUsageLedger,
    ScriptedReply,
)

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "pricing_test.yaml"
REPO_PRICING = Path(__file__).resolve().parents[2] / "config" / "pricing.yaml"
SLUG = "le-petit-prince-a71c0e94"
OTHER = "vol-de-nuit-0000beef"

MONDAY_03 = datetime(2026, 1, 5, 3, 0, tzinfo=UTC)
MONDAY_05 = datetime(2026, 1, 5, 5, 0, tzinfo=UTC)
SATURDAY_03 = datetime(2026, 1, 10, 3, 0, tzinfo=UTC)


@pytest.fixture
def grid() -> PricingGrid:
    return load_pricing(FIXTURE)


def _record(
    *,
    slug: str = SLUG,
    version: int = 1,
    step: str = "P9",
    model: str = "strong",
    cost: float = 1.0,
    at: datetime = MONDAY_05,
    status: CallStatus = CallStatus.OK,
) -> UsageRecord:
    return UsageRecord(
        slug=slug,
        version=version,
        step=step,
        provider="deepseek",
        model=model,
        input_tokens=100,
        cached_input_tokens=10,
        output_tokens=20,
        pages=None,
        pricing_window=PricingWindow.OFF_PEAK,
        unit_prices=UnitPrices(),
        cost_usd=cost,
        latency_ms=5,
        prompt_version="v1",
        status=status,
        timestamp=at,
    )


# --- grille et fenêtres (USE-03, SCH-01, SCH-02) --------------------------------------------------


def test_repository_pricing_file_is_valid() -> None:
    """Vérifie USE-03, SCH-01 : `config/pricing.yaml` est valide, versionné et daté."""
    grid = load_pricing(REPO_PRICING)

    assert grid.version == 1
    assert grid.effective_from.isoformat() == "2026-11-28"
    assert "deepseek/deepseek-v4-pro" in grid.models
    assert grid.models["vertex/deepseek-ocr-maas"].flat is not None


def test_repository_deepseek_windows_match_sch02() -> None:
    """Vérifie SCH-02 : lundi 03:00 UTC en heures pleines, lundi 05:00 creuses, samedi 03:00 creuses."""
    grid = load_pricing(REPO_PRICING)

    assert pricing_window(grid, "deepseek", MONDAY_03) is PricingWindow.PEAK
    assert pricing_window(grid, "deepseek", MONDAY_05) is PricingWindow.OFF_PEAK
    assert pricing_window(grid, "deepseek", SATURDAY_03) is PricingWindow.OFF_PEAK


@pytest.mark.parametrize(
    ("moment", "expected"),
    [
        (datetime(2026, 1, 5, 0, 59, tzinfo=UTC), PricingWindow.OFF_PEAK),
        (datetime(2026, 1, 5, 1, 0, tzinfo=UTC), PricingWindow.PEAK),
        (datetime(2026, 1, 5, 3, 59, tzinfo=UTC), PricingWindow.PEAK),
        (datetime(2026, 1, 5, 4, 0, tzinfo=UTC), PricingWindow.OFF_PEAK),
        (datetime(2026, 1, 9, 9, 59, tzinfo=UTC), PricingWindow.PEAK),
        (datetime(2026, 1, 11, 7, 0, tzinfo=UTC), PricingWindow.OFF_PEAK),
    ],
)
def test_window_bounds(grid: PricingGrid, moment: datetime, expected: PricingWindow) -> None:
    """Vérifie SCH-01 : début inclus, fin exclue, fenêtres par jour de la semaine en UTC."""
    assert pricing_window(grid, "deepseek", moment) is expected


def test_window_uses_utc_whatever_the_timezone(grid: PricingGrid) -> None:
    """Vérifie SCH-01 : une heure exprimée dans un autre fuseau est convertie en UTC."""
    paris = MONDAY_03.astimezone(__import__("zoneinfo").ZoneInfo("Europe/Paris"))
    assert pricing_window(grid, "deepseek", paris) is PricingWindow.PEAK


def test_provider_without_peak_is_flat(grid: PricingGrid) -> None:
    """Vérifie USE-01 : un fournisseur sans fenêtre (ou inconnu) a un tarif unique `flat`."""
    assert pricing_window(grid, "vertex", MONDAY_03) is PricingWindow.FLAT
    assert pricing_window(grid, "unknown", MONDAY_03) is PricingWindow.FLAT


def test_window_crossing_midnight(grid: PricingGrid) -> None:
    """Vérifie SCH-01 : une fenêtre qui traverse minuit couvre la fin de soirée et le début de nuit."""
    assert is_peak(grid, "night", datetime(2026, 1, 9, 23, 0, tzinfo=UTC))  # vendredi
    assert is_peak(grid, "night", datetime(2026, 1, 10, 1, 30, tzinfo=UTC))  # samedi
    assert not is_peak(grid, "night", datetime(2026, 1, 8, 23, 0, tzinfo=UTC))  # jeudi


def test_next_off_peak_start(grid: PricingGrid) -> None:
    """Vérifie SCH-01 : début de la prochaine fenêtre creuse."""
    assert next_off_peak_start(grid, "deepseek", MONDAY_03) == datetime(
        2026, 1, 5, 4, 0, tzinfo=UTC
    )
    assert next_off_peak_start(grid, "deepseek", MONDAY_05) == MONDAY_05
    assert next_off_peak_start(
        grid, "deepseek", datetime(2026, 1, 9, 9, 0, tzinfo=UTC)
    ) == datetime(2026, 1, 9, 10, 0, tzinfo=UTC)


def test_next_off_peak_start_across_midnight_and_chained_windows(grid: PricingGrid) -> None:
    """Vérifie SCH-01 : fenêtres pleines enchaînées à cheval sur minuit puis le week-end."""
    friday_late = datetime(2026, 1, 9, 23, 0, tzinfo=UTC)
    assert next_off_peak_start(grid, "night", friday_late) == datetime(
        2026, 1, 10, 3, 0, tzinfo=UTC
    )


# --- coût (USE-02, USE-03) -------------------------------------------------------------------------


def test_cost_peak_then_off_peak(grid: PricingGrid) -> None:
    """Vérifie USE-02 : coût d'un appel avec tokens d'entrée, en cache et de sortie, heures pleines puis creuses."""
    usage = TokenUsage(input_tokens=1_000_000, cached_input_tokens=2_000_000, output_tokens=500_000)

    peak = compute_pricing(grid, "deepseek", "strong", usage, MONDAY_03)
    off = compute_pricing(grid, "deepseek", "strong", usage, MONDAY_05)

    assert peak.window is PricingWindow.PEAK
    assert peak.cost_usd == pytest.approx(2.0 + 2 * 0.5 + 0.5 * 8.0)
    assert peak.unit_prices.input == 2.0
    assert off.window is PricingWindow.OFF_PEAK
    assert off.cost_usd == pytest.approx(1.0 + 2 * 0.25 + 0.5 * 4.0)


def test_cost_per_page(grid: PricingGrid) -> None:
    """Vérifie USE-03 : coût d'un appel facturé à la page (DeepSeek-OCR)."""
    usage = TokenUsage(input_tokens=1000, output_tokens=2000, pages=3)

    pricing = compute_pricing(grid, "vertex", "ocr", usage, MONDAY_03)

    assert pricing.window is PricingWindow.FLAT
    assert pricing.unit_prices.page == 0.001
    assert pricing.cost_usd == pytest.approx(1000 * 0.3 / 1e6 + 2000 * 1.2 / 1e6 + 3 * 0.001)


def test_unknown_price_with_consumption_is_an_error(grid: PricingGrid) -> None:
    """Vérifie USE-02 : un prix non renseigné pour des tokens consommés n'est pas compté comme gratuit."""
    with pytest.raises(PriceUnknownError) as excinfo:
        compute_pricing(
            grid, "deepseek", "unpriced", TokenUsage(input_tokens=10, output_tokens=1), MONDAY_05
        )
    assert excinfo.value.code == "PRICE_UNKNOWN"

    only_output = compute_pricing(
        grid, "deepseek", "unpriced", TokenUsage(output_tokens=2_000_000), MONDAY_05
    )
    assert only_output.cost_usd == pytest.approx(1.0)

    with pytest.raises(PriceUnknownError):
        compute_pricing(grid, "deepseek", "absent-model", TokenUsage(), MONDAY_05)


def test_pricing_function_feeds_recorder(grid: PricingGrid) -> None:
    """Vérifie USE-02, GEN-16 : le coût est calculé au moment de l'appel et enregistré dans le registre."""
    ledger, tracer, clock = FakeUsageLedger(), FakeTracer(), FakeClock(MONDAY_03)
    recorder = ModelCallRecorder(
        ledger=ledger, tracer=tracer, clock=clock, pricing=pricing_function(grid)
    )
    llm = FakeLLMProvider(
        recorder,
        [ScriptedReply(text="ok", usage=TokenUsage(input_tokens=1_000_000))],
        provider="deepseek",
        model="strong",
    )

    llm.complete(
        LLMRequest(
            context=CallContext(slug=SLUG, version=1, step="P9"),
            prompt_name="p9_summarize_map",
            prompt_version="v1",
            messages=[ChatMessage(role="user", content="x")],
        )
    )

    [(_, record)] = ledger.entries
    assert record.pricing_window is PricingWindow.PEAK
    assert record.cost_usd == pytest.approx(2.0)
    assert record.unit_prices.input == 2.0


# --- registre (USE-04, USE-07) ---------------------------------------------------------------------


def test_record_written_to_ledger_and_usage_jsonl() -> None:
    """Vérifie USE-04 : l'enregistrement est écrit dans le registre et dans `usage.jsonl`."""
    inner, storage = FakeUsageLedger(), FakeStorage()
    ledger = JsonlMirrorLedger(inner, storage)

    first_id = ledger.record(_record(step="P9"))
    ledger.record(_record(step="P10", version=1))
    ledger.record(_record(version=2))

    assert first_id == "usage-1"
    assert len(inner.entries) == 3
    lines = storage.read(paths.usage_jsonl(SLUG, 1)).decode().splitlines()
    assert [UsageRecord.model_validate_json(line).step for line in lines] == ["P9", "P10"]
    assert len(storage.read(paths.usage_jsonl(SLUG, 2)).decode().splitlines()) == 1
    assert ledger.list_records(slug=SLUG, version=1) == inner.list_records(slug=SLUG, version=1)


def test_failed_call_is_recorded() -> None:
    """Vérifie USE-07 : un appel en erreur est enregistré, avec ses tokens."""
    ledger, storage = FakeUsageLedger(), FakeStorage()
    recorder = ModelCallRecorder(
        ledger=JsonlMirrorLedger(ledger, storage), tracer=FakeTracer(), clock=FakeClock()
    )
    llm = FakeLLMProvider(
        recorder, [ScriptedReply(error=TimeoutError("slow"), usage=TokenUsage(input_tokens=7))]
    )

    with pytest.raises(TimeoutError):
        llm.complete(
            LLMRequest(
                context=CallContext(slug=SLUG, version=1, step="P3"),
                prompt_name="p3_metadata",
                prompt_version="v1",
                messages=[ChatMessage(role="user", content="x")],
            )
        )

    [(_, record)] = ledger.entries
    assert (record.status, record.input_tokens) == (CallStatus.ERROR, 7)
    assert b'"status":"error"' in storage.read(paths.usage_jsonl(SLUG, 1))


# --- agrégations (USE-05) --------------------------------------------------------------------------


def test_aggregations_by_every_dimension() -> None:
    """Vérifie USE-05 : agrégations par document, version, étape, modèle, utilisateur et mois."""
    records = [
        _record(slug=SLUG, version=1, step="P9", model="strong", cost=1.0, at=MONDAY_05),
        _record(slug=SLUG, version=2, step="P10", model="strong", cost=2.0, at=MONDAY_05),
        _record(
            slug=OTHER,
            version=1,
            step="P9",
            model="flash",
            cost=4.0,
            at=datetime(2026, 2, 1, tzinfo=UTC),
        ),
    ]
    owners = {SLUG: "u1", OTHER: "u2"}

    def costs(by: str) -> dict[str, float]:
        return {
            key: totals.cost_usd for key, totals in aggregate(records, by, owners=owners).items()
        }  # type: ignore[arg-type]

    assert costs("document") == {SLUG: 3.0, OTHER: 4.0}
    assert costs("version") == {f"{SLUG}/v1": 1.0, f"{SLUG}/v2": 2.0, f"{OTHER}/v1": 4.0}
    assert costs("step") == {"P9": 5.0, "P10": 2.0}
    assert costs("model") == {"deepseek/strong": 3.0, "deepseek/flash": 4.0}
    assert costs("user") == {"u1": 3.0, "u2": 4.0}
    assert costs("month") == {"2026-01": 3.0, "2026-02": 4.0}

    totals = aggregate(records, "document")[SLUG]
    assert (
        totals.calls,
        totals.input_tokens,
        totals.cached_input_tokens,
        totals.output_tokens,
    ) == (2, 200, 20, 40)


def test_aggregation_by_user_needs_owners() -> None:
    """Vérifie USE-05 : l'agrégation par utilisateur passe par le propriétaire du document."""
    with pytest.raises(ValueError, match="owners"):
        aggregate([_record()], "user")


def test_summary_per_step_and_model() -> None:
    """Vérifie USE-05 : résumé de consommation d'un document (total, par étape, par modèle)."""
    summary = summarize([_record(step="P9", cost=1.0), _record(step="P11", cost=0.5)])

    assert summary.total.cost_usd == pytest.approx(1.5)
    assert summary.total.calls == 2
    assert set(summary.by_step) == {"P9", "P11"}
    assert summary.by_model["deepseek/strong"].calls == 2


# --- quotas (USE-06, ROLE-14, ROLE-15) -------------------------------------------------------------


def _quota_world(limit: float | None) -> tuple[QuotaGuard, FakeUsageLedger, FakeStateStore]:
    ledger, store = FakeUsageLedger(), FakeStateStore()
    store.save_book(Book(slug=SLUG, sha256="a" * 64, original_filename="x.pdf", owner_id="u1"))
    store.save_book(Book(slug=OTHER, sha256="b" * 64, original_filename="y.pdf", owner_id="u2"))
    store.save_user(
        User(
            id="u1",
            email="u1@example.org",
            display_name="U1",
            role=Role.ONESHOT,
            quotas=Quotas(cost_per_month_usd=limit),
            created_at=MONDAY_03,
        )
    )
    return QuotaGuard(ledger=ledger, store=store), ledger, store


def test_cost_quota_exceeded_raises_explicit_error() -> None:
    """Vérifie USE-06, ROLE-14, ROLE-15 : une étape qui ferait dépasser le quota échoue avec `QUOTA_EXCEEDED`."""
    guard, ledger, _ = _quota_world(limit=5.0)
    ledger.record(_record(cost=4.0, at=MONDAY_05))
    ledger.record(_record(slug=OTHER, cost=100.0, at=MONDAY_05))  # autre utilisateur
    ledger.record(_record(cost=100.0, at=MONDAY_05 - timedelta(days=40)))  # mois précédent

    guard.check_cost("u1", now=MONDAY_05, estimated_cost_usd=0.5)
    with pytest.raises(QuotaExceededError) as excinfo:
        guard.check_cost("u1", now=MONDAY_05, estimated_cost_usd=1.5)

    assert excinfo.value.code == "QUOTA_EXCEEDED"
    assert "5.00" in str(excinfo.value)
    assert "4.00" in str(excinfo.value)


def test_no_quota_means_no_limit() -> None:
    """Vérifie ROLE-14 : sans quota de coût, aucune limite n'est appliquée."""
    guard, ledger, _ = _quota_world(limit=None)
    ledger.record(_record(cost=1000.0))

    guard.check_cost("u1", now=MONDAY_05, estimated_cost_usd=10.0)


def test_role_quotas_apply_unless_user_overrides() -> None:
    """Vérifie ROLE-14 : les quotas par rôle s'appliquent, un quota propre à l'utilisateur les remplace."""
    defaults = {
        Role.ONESHOT: Quotas(pending_requests=1, pages_per_month=500, cost_per_month_usd=10.0)
    }
    user = User(
        id="u1",
        email="u1@example.org",
        display_name="U1",
        role=Role.ONESHOT,
        quotas=Quotas(cost_per_month_usd=2.0),
        created_at=MONDAY_03,
    )

    quotas = effective_quotas(user, defaults)

    assert quotas == Quotas(pending_requests=1, pages_per_month=500, cost_per_month_usd=2.0)
    assert effective_quotas(user.model_copy(update={"role": Role.ADMIN}), defaults) == user.quotas


def test_role_defaults_used_by_guard() -> None:
    """Vérifie ROLE-14, USE-06 : le contrôle applique le quota du rôle si l'utilisateur n'en a pas."""
    guard, ledger, _ = _quota_world(limit=None)
    guard.role_quotas = {Role.ONESHOT: Quotas(cost_per_month_usd=1.0)}
    ledger.record(_record(cost=0.9))

    with pytest.raises(QuotaExceededError):
        guard.check_cost("u1", now=MONDAY_05, estimated_cost_usd=0.2)


def test_unknown_user_is_refused() -> None:
    """Vérifie ROLE-15 : un utilisateur inconnu ne peut pas consommer."""
    guard, _, _ = _quota_world(limit=1.0)

    with pytest.raises(QuotaExceededError, match="unknown user"):
        guard.check_cost("ghost", now=MONDAY_05)


def test_ledger_filter_since() -> None:
    """Vérifie USE-05 : le registre filtre les enregistrements depuis une date (mois courant)."""
    ledger = FakeUsageLedger()
    ledger.record(_record(at=MONDAY_05 - timedelta(days=40)))
    ledger.record(_record(at=MONDAY_05))

    assert len(ledger.list_records(since=datetime(2026, 1, 1, tzinfo=UTC))) == 1


def test_invalid_grid_entries_are_rejected() -> None:
    """Vérifie USE-03 : heure mal formée et modèle sans prix sont refusés."""
    from pydantic import ValidationError

    with pytest.raises(ValidationError, match="HH:MM"):
        PricingGrid.model_validate(
            {
                "version": 1,
                "effective_from": "2026-01-01",
                "windows": {"x": {"peak": [{"days": ["mon"], "start": "25:00", "end": "02:00"}]}},
            }
        )
    with pytest.raises(ValidationError, match="flat"):
        PricingGrid.model_validate(
            {
                "version": 1,
                "effective_from": "2026-01-01",
                "models": {"x/y": {"peak": {"input": 1.0}}},
            }
        )


def test_windowed_prices_need_provider_windows(tmp_path: Path) -> None:
    """Vérifie USE-03, SCH-01 : des prix par fenêtre chez un fournisseur sans fenêtre sont refusés au chargement."""
    from delonghi.core.errors import ConfigError

    bad = tmp_path / "pricing.yaml"
    bad.write_text(
        "version: 1\neffective_from: 2026-01-01\nwindows: {vertex: {peak: []}}\n"
        "models:\n  vertex/x: {peak: {input: 1, output: 1}, off_peak: {input: 1, output: 1}}\n",
        encoding="utf-8",
    )
    with pytest.raises(ConfigError, match="no peak window"):
        load_pricing(bad)


def test_unreadable_pricing_file_is_a_config_error(tmp_path: Path) -> None:
    """Vérifie USE-03 : un fichier de tarifs illisible lève une erreur de configuration."""
    from delonghi.core.errors import ConfigError

    with pytest.raises(ConfigError):
        load_pricing(tmp_path / "absent.yaml")


def test_naive_datetime_is_refused(grid: PricingGrid) -> None:
    """Vérifie SCH-01 : une heure sans fuseau est refusée (fenêtres définies en UTC)."""
    with pytest.raises(ValueError, match="timezone"):
        is_peak(grid, "deepseek", datetime(2026, 1, 5, 3, 0))


def test_unknown_provider_is_never_peak(grid: PricingGrid) -> None:
    """Vérifie SCH-01 : un fournisseur sans fenêtre n'est jamais en heures pleines."""
    assert not is_peak(grid, "unknown", MONDAY_03)
    assert next_off_peak_start(grid, "unknown", MONDAY_03) == MONDAY_03


def test_always_peak_provider_is_reported(grid: PricingGrid) -> None:
    """Vérifie SCH-01 : un fournisseur sans aucune heure creuse est signalé."""
    from delonghi.core.errors import ConfigError
    from delonghi.core.pricing import ProviderWindows, WindowRule

    grid.windows["always"] = ProviderWindows(
        peak=[
            WindowRule(
                days=["mon", "tue", "wed", "thu", "fri", "sat", "sun"], start="00:00", end="00:00"
            )
        ]
    )
    with pytest.raises(ConfigError, match="no off-peak"):
        next_off_peak_start(grid, "always", MONDAY_03)


def test_unknown_cached_price_falls_back_to_input_price(grid: PricingGrid) -> None:
    """Vérifie USE-02 : un prix « entrée en cache » inconnu est compté au prix d'entrée (pas de remise supposée)."""
    usage = TokenUsage(input_tokens=0, cached_input_tokens=1_000_000, output_tokens=0, pages=2)

    pricing = compute_pricing(grid, "vertex", "ocr", usage, MONDAY_05)

    assert pricing.cost_usd == pytest.approx(0.3 + 2 * 0.001)


def test_model_prices_are_checked_before_any_call(grid: PricingGrid) -> None:
    """Vérifie USE-02 : (OPEN-06) un modèle sans prix d'entrée ou de sortie est refusé avant tout appel."""
    from delonghi.core.pricing import check_model_prices

    check_model_prices(grid, "deepseek", "strong")
    with pytest.raises(PriceUnknownError, match="input/output"):
        check_model_prices(grid, "deepseek", "unpriced")
    with pytest.raises(PriceUnknownError, match="not in the pricing grid"):
        check_model_prices(grid, "deepseek", "absent")


def test_container_refuses_unpriced_configured_models(grid: PricingGrid) -> None:
    """Vérifie USE-02 : (OPEN-06) un modèle configuré sans prix d'entrée ou de sortie est refusé au démarrage."""
    from delonghi.core.config import load_config
    from delonghi.core.container import build_ports
    from tests.fakes import fake_registry

    config = load_config({"models": {"strong": {"provider": "deepseek", "model": "unpriced"}}})

    with pytest.raises(PriceUnknownError) as excinfo:
        build_ports(config, fake_registry(), pricing_grid=grid)
    assert "deepseek/" in str(excinfo.value)


def test_repository_grid_prices_the_default_models() -> None:
    """Vérifie USE-03 : (OPEN-06) la grille du dépôt tarifie les modèles de la configuration par défaut, ou les refuse explicitement."""
    from delonghi.core.config import load_config
    from delonghi.core.pricing import check_model_prices

    grid, config = load_pricing(REPO_PRICING), load_config()
    for spec in (config.models.light, config.models.strong, config.models.vision):
        try:
            check_model_prices(grid, spec.provider, spec.model)
        except PriceUnknownError as exc:
            assert exc.code == "PRICE_UNKNOWN"


def test_container_prices_calls_and_mirrors_usage(grid: PricingGrid) -> None:
    """Vérifie USE-02, USE-04 : le conteneur tarifie les appels et écrit `usage.jsonl`."""
    from delonghi.core.config import load_config
    from delonghi.core.container import build_ports
    from tests.fakes import fake_registry

    config = load_config(
        {
            "models": {
                "light": {"provider": "deepseek", "model": "strong"},
                "strong": {"provider": "deepseek", "model": "strong"},
                "vision": {"provider": "vertex", "model": "ocr"},
            }
        }
    )
    ports = build_ports(config, fake_registry(), pricing_grid=grid)
    clock = ports.clock
    assert isinstance(clock, FakeClock)
    clock.set(MONDAY_05)
    strong = ports.llm["strong"]
    assert isinstance(strong, FakeLLMProvider)
    strong.script([ScriptedReply(text="ok", usage=TokenUsage(output_tokens=1_000_000))])

    strong.complete(
        LLMRequest(
            context=CallContext(slug=SLUG, version=1, step="P9"),
            prompt_name="p9_summarize_map",
            prompt_version="v1",
            messages=[ChatMessage(role="user", content="x")],
        )
    )

    [record] = ports.usage_ledger.list_records(slug=SLUG)
    assert record.cost_usd == pytest.approx(4.0)
    line = ports.storage.read(paths.usage_jsonl(SLUG, 1)).decode()
    assert UsageRecord.model_validate_json(line).cost_usd == pytest.approx(4.0)


def test_pricing_failure_still_records_the_call() -> None:
    """Vérifie GEN-16, USE-07 : même si le calcul du coût échoue, l'appel effectué est enregistré."""
    ledger, tracer = FakeUsageLedger(), FakeTracer()

    def broken(provider: str, model: str, usage: TokenUsage, at: datetime) -> object:
        raise PriceUnknownError("grid changed")

    recorder = ModelCallRecorder(ledger=ledger, tracer=tracer, clock=FakeClock(), pricing=broken)  # type: ignore[arg-type]
    llm = FakeLLMProvider(recorder, [ScriptedReply(text="ok", usage=TokenUsage(input_tokens=5))])

    with pytest.raises(PriceUnknownError):
        llm.complete(
            LLMRequest(
                context=CallContext(slug=SLUG, version=1, step="P9"),
                prompt_name="p9",
                prompt_version="v1",
                messages=[ChatMessage(role="user", content="x")],
            )
        )

    [(_, record)] = ledger.entries
    assert (record.input_tokens, record.status) == (5, CallStatus.ERROR)
    [(_, end)] = tracer.generations
    assert end is not None and end.error == "grid changed"


def test_quota_reached_refuses_even_without_estimate() -> None:
    """Vérifie USE-06 : un quota déjà atteint refuse toute nouvelle étape, même d'estimation nulle."""
    guard, ledger, _ = _quota_world(limit=5.0)
    ledger.record(_record(cost=5.0))

    with pytest.raises(QuotaExceededError):
        guard.check_cost("u1", now=MONDAY_05)


def test_step_over_quota_fails_with_quota_exceeded() -> None:
    """Vérifie USE-06, ROLE-15 : une étape qui appelle un modèle au-delà du quota passe à `failed` avec `QUOTA_EXCEEDED`."""
    from dataclasses import dataclass

    from delonghi.core.config import load_config
    from delonghi.core.container import build_ports
    from delonghi.core.models import (
        IngestionJob,
        JobMode,
        JobStep,
        LlmSchedule,
        ReviewGate,
        Sequence,
        StepStatus,
    )
    from delonghi.core.orchestrator import Orchestrator
    from delonghi.core.steps import StepContext, StepResult
    from tests.fakes import fake_registry

    @dataclass
    class Noop:
        id: str
        name: str = "noop"
        depends_on: tuple[str, ...] = ()

        def run(self, ctx: StepContext) -> StepResult:
            return StepResult()

    ports = build_ports(load_config(), fake_registry())
    guard, ledger, _ = _quota_world(limit=1.0)
    ledger.record(_record(cost=1.0, at=ports.clock.now()))
    ports.state_store.save_job(
        IngestionJob(
            id="job-1",
            slug=SLUG,
            version=1,
            user_id="u1",
            mode=JobMode.ONESHOT,
            llm_schedule=LlmSchedule.NOW,
            review_gate=ReviewGate.REQUIRED,
            status=StepStatus.PENDING,
            sequence=Sequence.A,
            steps=[JobStep(step="P0"), JobStep(step="P1")],
            created_at=ports.clock.now(),
        )
    )
    orchestrator = Orchestrator(
        ports=ports,
        config=load_config(),
        steps=[Noop("P0"), Noop("P1", depends_on=("P0",))],
        quota_guard=guard,
    )

    free = orchestrator.run_step("job-1", "P0")
    paid = orchestrator.run_step("job-1", "P1")

    assert free.status is StepStatus.DONE
    assert paid.status is StepStatus.FAILED
    assert paid.error is not None and paid.error.code == "QUOTA_EXCEEDED"
