"""`SqliteUsageLedger`: local usage ledger in SQLite (ARCH-26, USE-04).

Standard-library `sqlite3` only. Records are stored as JSON with indexed filter columns.
Timestamps are stored in UTC ISO format so that text comparison follows time order.
"""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime
from pathlib import Path

from delonghi.core.models import UsageRecord

_SCHEMA = """
CREATE TABLE IF NOT EXISTS usage (
    seq       INTEGER PRIMARY KEY AUTOINCREMENT,
    slug      TEXT NOT NULL,
    version   INTEGER NOT NULL,
    timestamp TEXT NOT NULL,
    data      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS usage_slug_version ON usage (slug, version);
CREATE INDEX IF NOT EXISTS usage_timestamp ON usage (timestamp);
"""


def _utc_text(moment: datetime) -> str:
    return moment.astimezone(UTC).isoformat()


class SqliteUsageLedger:
    def __init__(self, database: Path | str = "usage.db") -> None:
        if isinstance(database, Path):
            database.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(database), check_same_thread=False)
        self._conn.executescript(_SCHEMA)

    def close(self) -> None:
        self._conn.close()

    def record(self, record: UsageRecord) -> str:
        with self._conn:
            cursor = self._conn.execute(
                "INSERT INTO usage (slug, version, timestamp, data) VALUES (?, ?, ?, ?)",
                (
                    record.slug,
                    record.version,
                    _utc_text(record.timestamp),
                    record.model_dump_json(),
                ),
            )
        return f"usage-{cursor.lastrowid}"

    def list_records(
        self,
        *,
        slug: str | None = None,
        version: int | None = None,
        since: datetime | None = None,
    ) -> list[UsageRecord]:
        clauses: list[str] = []
        params: list[object] = []
        if slug is not None:
            clauses.append("slug = ?")
            params.append(slug)
        if version is not None:
            clauses.append("version = ?")
            params.append(version)
        if since is not None:
            clauses.append("timestamp >= ?")
            params.append(_utc_text(since))
        where = " AND ".join(clauses) or "1 = 1"
        rows = self._conn.execute(
            f"SELECT data FROM usage WHERE {where} ORDER BY seq", params
        ).fetchall()
        return [UsageRecord.model_validate_json(row[0]) for row in rows]
