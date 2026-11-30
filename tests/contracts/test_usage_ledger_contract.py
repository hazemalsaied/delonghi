"""Contrat du port `UsageLedger`, vérifié sur chaque implémentation (ARCH-26, ARCH-30)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from delonghi.core.models import CallStatus, PricingWindow, UsageRecord
from delonghi.core.models.usage import UnitPrices
from delonghi.core.ports import UsageLedger

T0 = datetime(2026, 1, 5, 12, 0, tzinfo=UTC)


def _record(slug: str, version: int, at: datetime = T0, cost: float = 0.1) -> UsageRecord:
    return UsageRecord(
        slug=slug,
        version=version,
        step="P9",
        provider="deepseek",
        model="deepseek-v4-pro",
        input_tokens=10,
        cached_input_tokens=0,
        output_tokens=5,
        pricing_window=PricingWindow.OFF_PEAK,
        unit_prices=UnitPrices(input=1.0, output=4.0),
        cost_usd=cost,
        latency_ms=12,
        prompt_version="v1",
        status=CallStatus.OK,
        timestamp=at,
    )


def test_record_returns_distinct_ids_and_round_trips(usage_ledger: UsageLedger) -> None:
    """Vérifie USE-01, USE-04 : chaque enregistrement reçoit un identifiant distinct et se relit à l'identique."""
    first = _record("doc-a-0000000a", 1)
    ids = {usage_ledger.record(first), usage_ledger.record(_record("doc-a-0000000a", 2))}

    assert len(ids) == 2
    assert usage_ledger.list_records(slug="doc-a-0000000a", version=1) == [first]


def test_filters_by_slug_version_and_since(usage_ledger: UsageLedger) -> None:
    """Vérifie USE-05 : filtres par document, version et date, dans l'ordre d'enregistrement."""
    usage_ledger.record(_record("doc-a-0000000a", 1, T0 - timedelta(days=40), cost=1.0))
    usage_ledger.record(_record("doc-a-0000000a", 1, T0, cost=2.0))
    usage_ledger.record(_record("doc-b-0000000b", 1, T0, cost=3.0))

    assert [r.cost_usd for r in usage_ledger.list_records()] == [1.0, 2.0, 3.0]
    assert [r.cost_usd for r in usage_ledger.list_records(slug="doc-a-0000000a")] == [1.0, 2.0]
    assert [r.cost_usd for r in usage_ledger.list_records(since=T0 - timedelta(days=1))] == [
        2.0,
        3.0,
    ]
    assert usage_ledger.list_records(slug="doc-a-0000000a", version=2) == []
