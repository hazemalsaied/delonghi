"""`UsageLedger` port: record of model calls (ARCH-26). Aggregations and quotas: `delonghi.core.usage`."""

from __future__ import annotations

from datetime import datetime
from typing import Protocol, runtime_checkable

from delonghi.core.models import UsageRecord


@runtime_checkable
class UsageLedger(Protocol):
    def record(self, record: UsageRecord) -> str:
        """Store a record and return its identifier."""
        ...

    def list_records(
        self,
        *,
        slug: str | None = None,
        version: int | None = None,
        since: datetime | None = None,
    ) -> list[UsageRecord]:
        """Records in recording order; `since` keeps those with `timestamp >= since`."""
        ...
