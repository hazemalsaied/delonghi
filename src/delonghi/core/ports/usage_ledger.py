"""`UsageLedger` port: record of model calls (ARCH-26). Aggregations and quotas come with T-009."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from delonghi.core.models import UsageRecord


@runtime_checkable
class UsageLedger(Protocol):
    def record(self, record: UsageRecord) -> str:
        """Store a record and return its identifier."""
        ...

    def list_records(
        self, *, slug: str | None = None, version: int | None = None
    ) -> list[UsageRecord]: ...
