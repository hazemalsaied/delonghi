"""`StateStore` port backed by Firestore (ARCH-03, DATA-11, DATA-12, ADR-006)."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel

from delonghi.core.errors import StateDocumentTooLargeError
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

_MAX_DOCUMENT_BYTES = 900 * 1024  # DATA-12

_BOOKS = "books"
_JOBS = "jobs"
_REQUESTS = "requests"
_USERS = "users"
_PROFILES = "translation_profiles"
_ADMIN = "admin_defaults"


def _check_size(model: BaseModel) -> None:
    """Reject a document above 900 KiB (DATA-12), measured as serialized JSON bytes.

    This is an approximation: Firestore's own on-disk encoding (field names,
    index overhead) is slightly larger than the raw JSON. The 900 KiB threshold
    already leaves margin under Firestore's real 1 MiB document limit, so this
    stays a safe, if not exact, proxy for the actual stored size.
    """
    size = len(model.model_dump_json().encode("utf-8"))
    if size > _MAX_DOCUMENT_BYTES:
        raise StateDocumentTooLargeError(
            f"Firestore document exceeds 900 KiB ({size} bytes, DATA-12)"
        )


class FirestoreStateStore:
    """Documents, jobs, requests and users as Firestore documents (ADR-006)."""

    def __init__(self, client: Any) -> None:
        self._client = client

    def _put(self, collection: str, doc_id: str, model: BaseModel) -> None:
        _check_size(model)
        self._client.collection(collection).document(doc_id).set(model.model_dump(mode="json"))

    def _get[M: BaseModel](self, collection: str, doc_id: str, model_type: type[M]) -> M | None:
        snapshot = self._client.collection(collection).document(doc_id).get()
        if not snapshot.exists:
            return None
        return model_type.model_validate(snapshot.to_dict())

    def _list[M: BaseModel](self, collection: str, model_type: type[M]) -> list[M]:
        snapshots = sorted(self._client.collection(collection).stream(), key=lambda s: s.id)
        return [model_type.model_validate(s.to_dict()) for s in snapshots]

    # --- books ---------------------------------------------------------------------------------

    def get_book(self, slug: str) -> Book | None:
        return self._get(_BOOKS, slug, Book)

    def save_book(self, book: Book) -> None:
        self._put(_BOOKS, book.slug, book)

    def list_books(
        self, *, state: DocumentState | None = None, owner_id: str | None = None
    ) -> list[Book]:
        return [
            b
            for b in self._list(_BOOKS, Book)
            if (state is None or b.state == state) and (owner_id is None or b.owner_id == owner_id)
        ]

    # --- jobs ----------------------------------------------------------------------------------

    def get_job(self, job_id: str) -> IngestionJob | None:
        return self._get(_JOBS, job_id, IngestionJob)

    def save_job(self, job: IngestionJob) -> None:
        self._put(_JOBS, job.id, job)

    def list_jobs(
        self, *, slug: str | None = None, status: StepStatus | None = None
    ) -> list[IngestionJob]:
        return [
            j
            for j in self._list(_JOBS, IngestionJob)
            if (slug is None or j.slug == slug) and (status is None or j.status == status)
        ]

    # --- requests ------------------------------------------------------------------------------

    def get_request(self, request_id: str) -> IngestionRequest | None:
        return self._get(_REQUESTS, request_id, IngestionRequest)

    def save_request(self, request: IngestionRequest) -> None:
        self._put(_REQUESTS, request.id, request)

    def list_requests(
        self, *, status: RequestStatus | None = None, user_id: str | None = None
    ) -> list[IngestionRequest]:
        return [
            r
            for r in self._list(_REQUESTS, IngestionRequest)
            if (status is None or r.status == status) and (user_id is None or r.user_id == user_id)
        ]

    # --- users ---------------------------------------------------------------------------------

    def get_user(self, user_id: str) -> User | None:
        return self._get(_USERS, user_id, User)

    def save_user(self, user: User) -> None:
        self._put(_USERS, user.id, user)

    def list_users(self) -> list[User]:
        return self._list(_USERS, User)

    # --- translation profiles ------------------------------------------------------------------

    def get_translation_profile(self, profile_id: str) -> TranslationProfile | None:
        return self._get(_PROFILES, profile_id, TranslationProfile)

    def save_translation_profile(self, profile: TranslationProfile) -> None:
        self._put(_PROFILES, profile.id, profile)

    def list_translation_profiles(self, *, owner: str | None = None) -> list[TranslationProfile]:
        return [
            p
            for p in self._list(_PROFILES, TranslationProfile)
            if owner is None or p.owner == owner
        ]

    def delete_translation_profile(self, profile_id: str) -> None:
        self._client.collection(_PROFILES).document(profile_id).delete()

    # --- admin defaults (DATA-13) --------------------------------------------------------------

    def get_admin_defaults(self) -> AdminDefaults | None:
        return self._get(_ADMIN, ADMIN_DEFAULTS_ID, AdminDefaults)

    def save_admin_defaults(self, defaults: AdminDefaults) -> None:
        self._put(_ADMIN, ADMIN_DEFAULTS_ID, defaults)
