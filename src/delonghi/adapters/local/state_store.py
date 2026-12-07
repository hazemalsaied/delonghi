"""`SqliteStateStore`: local state in SQLite (ARCH-02, GEN-10).

Standard-library `sqlite3` only. Entities are stored as JSON with a few indexed
columns for filtering; job steps live inside the job document.
"""

from __future__ import annotations

import sqlite3
from importlib.resources import files
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from delonghi.core.models import (
    ADMIN_DEFAULTS_ID,
    AdminDefaults,
    Book,
    DocumentState,
    IngestionJob,
    IngestionRequest,
    RequestStatus,
    StepStatus,
    TranslationProfile,
    User,
)

_SCHEMA = files("delonghi.adapters.local").joinpath("schema.sql").read_text(encoding="utf-8")


class SqliteStateStore:
    def __init__(self, database: Path | str = "state.db") -> None:
        if isinstance(database, Path):
            database.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(database))
        self._conn.executescript(_SCHEMA)

    def close(self) -> None:
        self._conn.close()

    # --- helpers -------------------------------------------------------------------------------

    def _upsert(self, table: str, columns: dict[str, Any], model: BaseModel) -> None:
        values = {**columns, "data": model.model_dump_json()}
        names = ", ".join(values)
        marks = ", ".join(f":{name}" for name in values)
        with self._conn:
            self._conn.execute(f"INSERT OR REPLACE INTO {table} ({names}) VALUES ({marks})", values)

    def _select[M: BaseModel](
        self, model: type[M], table: str, key: str, filters: dict[str, Any]
    ) -> list[M]:
        active = {name: value for name, value in filters.items() if value is not None}
        where = " AND ".join(f"{name} = :{name}" for name in active) or "1 = 1"
        rows = self._conn.execute(
            f"SELECT data FROM {table} WHERE {where} ORDER BY {key}", active
        ).fetchall()
        return [model.model_validate_json(row[0]) for row in rows]

    def _get[M: BaseModel](self, model: type[M], table: str, key: str, value: str) -> M | None:
        found = self._select(model, table, key, {key: value})
        return found[0] if found else None

    # --- books ---------------------------------------------------------------------------------

    def get_book(self, slug: str) -> Book | None:
        return self._get(Book, "books", "slug", slug)

    def save_book(self, book: Book) -> None:
        self._upsert(
            "books",
            {
                "slug": book.slug,
                "owner_id": book.owner_id,
                "state": book.state,
                "sha256": book.sha256,
            },
            book,
        )

    def list_books(
        self, *, state: DocumentState | None = None, owner_id: str | None = None
    ) -> list[Book]:
        return self._select(Book, "books", "slug", {"state": state, "owner_id": owner_id})

    # --- jobs ----------------------------------------------------------------------------------

    def get_job(self, job_id: str) -> IngestionJob | None:
        return self._get(IngestionJob, "jobs", "id", job_id)

    def save_job(self, job: IngestionJob) -> None:
        self._upsert("jobs", {"id": job.id, "slug": job.slug, "status": job.status}, job)

    def list_jobs(
        self, *, slug: str | None = None, status: StepStatus | None = None
    ) -> list[IngestionJob]:
        return self._select(IngestionJob, "jobs", "id", {"slug": slug, "status": status})

    # --- requests ------------------------------------------------------------------------------

    def get_request(self, request_id: str) -> IngestionRequest | None:
        return self._get(IngestionRequest, "requests", "id", request_id)

    def save_request(self, request: IngestionRequest) -> None:
        self._upsert(
            "requests",
            {"id": request.id, "user_id": request.user_id, "status": request.status},
            request,
        )

    def list_requests(
        self, *, status: RequestStatus | None = None, user_id: str | None = None
    ) -> list[IngestionRequest]:
        return self._select(
            IngestionRequest, "requests", "id", {"status": status, "user_id": user_id}
        )

    # --- users ---------------------------------------------------------------------------------

    def get_user(self, user_id: str) -> User | None:
        return self._get(User, "users", "id", user_id)

    def save_user(self, user: User) -> None:
        self._upsert("users", {"id": user.id}, user)

    def list_users(self) -> list[User]:
        return self._select(User, "users", "id", {})

    # --- translation profiles ------------------------------------------------------------------

    def get_translation_profile(self, profile_id: str) -> TranslationProfile | None:
        return self._get(TranslationProfile, "translation_profiles", "id", profile_id)

    def save_translation_profile(self, profile: TranslationProfile) -> None:
        self._upsert("translation_profiles", {"id": profile.id, "owner": profile.owner}, profile)

    def list_translation_profiles(self, *, owner: str | None = None) -> list[TranslationProfile]:
        return self._select(TranslationProfile, "translation_profiles", "id", {"owner": owner})

    def delete_translation_profile(self, profile_id: str) -> None:
        with self._conn:
            self._conn.execute("DELETE FROM translation_profiles WHERE id = ?", (profile_id,))

    # --- admin defaults (DATA-13) --------------------------------------------------------------

    def get_admin_defaults(self) -> AdminDefaults | None:
        return self._get(AdminDefaults, "admin_defaults", "id", ADMIN_DEFAULTS_ID)

    def save_admin_defaults(self, defaults: AdminDefaults) -> None:
        self._upsert("admin_defaults", {"id": ADMIN_DEFAULTS_ID}, defaults)
