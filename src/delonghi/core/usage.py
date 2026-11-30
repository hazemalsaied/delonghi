"""Usage aggregation, `usage.jsonl` mirror and cost quotas (USE-04 to USE-06, ROLE-14, ROLE-15).

`UsageRecord` has no user field (USE-01): per-user figures go through the owner of
the document (`Book.owner_id`).
"""

from __future__ import annotations

import threading
from collections.abc import Iterable, Mapping
from datetime import UTC, datetime
from typing import Literal

from delonghi.core import paths
from delonghi.core.errors import QuotaExceededError
from delonghi.core.models import Quotas, Role, UsageRecord, UsageSummary, User
from delonghi.core.models.usage import UsageTotals
from delonghi.core.ports import StateStore, Storage, UsageLedger

Dimension = Literal["document", "version", "step", "model", "user", "month"]


# --- aggregation (USE-05) ---------------------------------------------------------------------


def _add(totals: UsageTotals, record: UsageRecord) -> UsageTotals:
    return UsageTotals(
        calls=totals.calls + 1,
        input_tokens=totals.input_tokens + record.input_tokens,
        cached_input_tokens=totals.cached_input_tokens + record.cached_input_tokens,
        output_tokens=totals.output_tokens + record.output_tokens,
        pages=totals.pages + (record.pages or 0),
        cost_usd=round(totals.cost_usd + record.cost_usd, 10),
    )


def _key(record: UsageRecord, by: Dimension, owners: Mapping[str, str] | None) -> str:
    match by:
        case "document":
            return record.slug
        case "version":
            return f"{record.slug}/v{record.version}"
        case "step":
            return record.step
        case "model":
            return f"{record.provider}/{record.model}"
        case "month":
            return record.timestamp.astimezone(UTC).strftime("%Y-%m")
        case "user":
            assert owners is not None
            return owners.get(record.slug, "unknown")


def aggregate(
    records: Iterable[UsageRecord], by: Dimension, *, owners: Mapping[str, str] | None = None
) -> dict[str, UsageTotals]:
    """Totals per document, version, step, model, user (via `owners`: slug → user) or month."""
    if by == "user" and owners is None:
        raise ValueError("aggregation by user needs `owners` (slug -> owner id)")
    result: dict[str, UsageTotals] = {}
    for record in records:
        key = _key(record, by, owners)
        result[key] = _add(result.get(key, UsageTotals()), record)
    return result


def summarize(records: Iterable[UsageRecord]) -> UsageSummary:
    """Per-document summary stored in `Book.usage_summary`."""
    items = list(records)
    total = UsageTotals()
    for record in items:
        total = _add(total, record)
    return UsageSummary(
        total=total, by_step=aggregate(items, "step"), by_model=aggregate(items, "model")
    )


# --- usage.jsonl mirror (USE-04) ----------------------------------------------------------------


class JsonlMirrorLedger:
    """`UsageLedger` that also appends each record to `runs/{slug}/v{n}/usage.jsonl`.

    The file is read and rewritten under a lock (O(n²) over a version, one process only).
    Several workers writing the same version would need one file per writer.
    """

    def __init__(self, inner: UsageLedger, storage: Storage) -> None:
        self.inner = inner
        self.storage = storage
        self._lock = threading.Lock()  # P9 runs units concurrently

    def record(self, record: UsageRecord) -> str:
        with self._lock:
            record_id = self.inner.record(record)
            path = paths.usage_jsonl(record.slug, record.version)
            existing = self.storage.read(path) if self.storage.exists(path) else b""
            self.storage.write(path, existing + record.model_dump_json().encode() + b"\n")
        return record_id

    def list_records(
        self,
        *,
        slug: str | None = None,
        version: int | None = None,
        since: datetime | None = None,
    ) -> list[UsageRecord]:
        return self.inner.list_records(slug=slug, version=version, since=since)


# --- quotas (USE-06, ROLE-14, ROLE-15) ------------------------------------------------------------


def effective_quotas(user: User, role_quotas: Mapping[Role, Quotas]) -> Quotas:
    """Role defaults (ROLE-14), overridden field by field by the user's own quotas."""
    base = role_quotas.get(user.role, Quotas())
    own = user.quotas
    return Quotas(
        pending_requests=own.pending_requests
        if own.pending_requests is not None
        else base.pending_requests,
        pages_per_month=own.pages_per_month
        if own.pages_per_month is not None
        else base.pages_per_month,
        cost_per_month_usd=own.cost_per_month_usd
        if own.cost_per_month_usd is not None
        else base.cost_per_month_usd,
    )


def month_start(now: datetime) -> datetime:
    utc = now.astimezone(UTC)
    return datetime(utc.year, utc.month, 1, tzinfo=UTC)


class QuotaGuard:
    """Monthly cost quota computed from the ledger (USE-06). Raise before a step runs."""

    def __init__(
        self,
        *,
        ledger: UsageLedger,
        store: StateStore,
        role_quotas: Mapping[Role, Quotas] | None = None,
    ) -> None:
        self.ledger = ledger
        self.store = store
        self.role_quotas: Mapping[Role, Quotas] = role_quotas or {}

    def month_cost(self, user_id: str, now: datetime) -> float:
        slugs = {book.slug for book in self.store.list_books(owner_id=user_id)}
        records = self.ledger.list_records(since=month_start(now))
        return round(sum(r.cost_usd for r in records if r.slug in slugs), 10)

    def check_cost(self, user_id: str, *, now: datetime, estimated_cost_usd: float = 0.0) -> None:
        user = self.store.get_user(user_id)
        if user is None:
            raise QuotaExceededError(f"unknown user {user_id}: no quota can be granted")
        limit = effective_quotas(user, self.role_quotas).cost_per_month_usd
        if limit is None:
            return
        spent = self.month_cost(user_id, now)
        if spent >= limit or spent + estimated_cost_usd > limit:
            raise QuotaExceededError(
                f"monthly cost quota exceeded for user {user_id}: spent {spent:.2f} USD "
                f"+ estimated {estimated_cost_usd:.2f} USD > limit {limit:.2f} USD"
            )
