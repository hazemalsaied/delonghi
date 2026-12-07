"""`StateStore` port: documents, jobs (with their steps), requests and users (ARCH-21)."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from delonghi.core.models import (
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


@runtime_checkable
class StateStore(Protocol):
    """Persistent state. `save_*` inserts or replaces; `get_*` returns `None` when absent."""

    def get_book(self, slug: str) -> Book | None: ...

    def save_book(self, book: Book) -> None: ...

    def list_books(
        self, *, state: DocumentState | None = None, owner_id: str | None = None
    ) -> list[Book]: ...

    def get_job(self, job_id: str) -> IngestionJob | None: ...

    def save_job(self, job: IngestionJob) -> None: ...

    def list_jobs(
        self, *, slug: str | None = None, status: StepStatus | None = None
    ) -> list[IngestionJob]: ...

    def get_request(self, request_id: str) -> IngestionRequest | None: ...

    def save_request(self, request: IngestionRequest) -> None: ...

    def list_requests(
        self, *, status: RequestStatus | None = None, user_id: str | None = None
    ) -> list[IngestionRequest]: ...

    def get_user(self, user_id: str) -> User | None: ...

    def save_user(self, user: User) -> None: ...

    def list_users(self) -> list[User]:
        """All users, sorted by id (ROLE-05, `GET /admin/users`)."""
        ...

    def get_translation_profile(self, profile_id: str) -> TranslationProfile | None: ...

    def save_translation_profile(self, profile: TranslationProfile) -> None: ...

    def list_translation_profiles(self, *, owner: str | None = None) -> list[TranslationProfile]:
        """Profiles sorted by id; `owner` keeps only that user's own profiles (P11-04)."""
        ...

    def delete_translation_profile(self, profile_id: str) -> None:
        """Remove a profile; a missing id is not an error."""
        ...

    def get_admin_defaults(self) -> AdminDefaults | None:
        """The singleton admin-editable defaults, `None` when never set (DATA-13)."""
        ...

    def save_admin_defaults(self, defaults: AdminDefaults) -> None: ...
