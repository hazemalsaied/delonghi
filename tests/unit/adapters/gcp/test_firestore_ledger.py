"""`FirestoreUsageLedger` (DATA-11, DATA-12): `UsageLedger` port backed by Firestore (ADR-006).

Isolated with a fake Firestore client (`tests/fakes/gcp.py`): no network call (QA-06).
Same contract as `tests/contracts/test_usage_ledger_contract.py` and the local
`SqliteUsageLedger` (`src/delonghi/adapters/local/usage_ledger.py`).

Expected signature (not yet implemented):
    class FirestoreUsageLedger:
        def __init__(self, client: firestore.Client) -> None: ...
        # implements delonghi.core.ports.usage_ledger.UsageLedger
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from delonghi.core.models import CallStatus, PricingWindow, UsageRecord
from delonghi.core.models.usage import UnitPrices
from delonghi.core.ports import UsageLedger
from tests.fakes.gcp import FakeFirestoreClient

T0 = datetime(2026, 1, 5, 12, 0, tzinfo=UTC)


def _ledger() -> object:
    from delonghi.adapters.gcp.firestore_ledger import FirestoreUsageLedger

    return FirestoreUsageLedger(FakeFirestoreClient())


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


def test_firestore_usage_ledger_implements_usage_ledger_protocol() -> None:
    """Vérifie DATA-11, ARCH-03 : `FirestoreUsageLedger` est une implémentation du port `UsageLedger`."""
    assert isinstance(_ledger(), UsageLedger)


def test_record_returns_distinct_ids_and_round_trips() -> None:
    """Vérifie DATA-11 : chaque enregistrement reçoit un identifiant distinct et se relit à l'identique."""
    ledger = _ledger()
    first = _record("doc-a-0000000a", 1)
    ids = {ledger.record(first), ledger.record(_record("doc-a-0000000a", 2))}

    assert len(ids) == 2
    assert ledger.list_records(slug="doc-a-0000000a", version=1) == [first]


def test_filters_by_slug_version_and_since() -> None:
    """Vérifie DATA-11 : les filtres par document, version et date se comportent comme le port générique."""
    ledger = _ledger()
    ledger.record(_record("doc-a-0000000a", 1, T0 - timedelta(days=40), cost=1.0))
    ledger.record(_record("doc-a-0000000a", 1, T0, cost=2.0))
    ledger.record(_record("doc-b-0000000b", 1, T0, cost=3.0))

    assert {r.cost_usd for r in ledger.list_records()} == {1.0, 2.0, 3.0}
    assert {r.cost_usd for r in ledger.list_records(slug="doc-a-0000000a")} == {1.0, 2.0}
    assert {r.cost_usd for r in ledger.list_records(since=T0 - timedelta(days=1))} == {2.0, 3.0}
    assert ledger.list_records(slug="doc-a-0000000a", version=2) == []


def test_record_above_document_size_limit_is_rejected() -> None:
    """Vérifie DATA-12 : un `UsageRecord` sérialisé au-delà de 900 Kio est refusé par `record`."""
    from delonghi.core.errors import StateDocumentTooLargeError

    ledger = _ledger()
    oversized = _record("doc-huge-00000001", 1).model_copy(
        update={"prompt_version": "x" * (921_600 + 1)}
    )

    with pytest.raises(StateDocumentTooLargeError) as excinfo:
        ledger.record(oversized)
    assert excinfo.value.code == "STATE_DOCUMENT_TOO_LARGE"
