"""Fixtures partagées pour les tests de l'API FastAPI (T-042).

Pas d'appel réseau (QA-06) : l'authentification est simulée par un faux
`TokenVerifier` qui n'importe jamais `firebase_admin`, et le stockage par
`FakeStorage` (`tests/fakes/infrastructure.py`) étendu avec `signed_url`
(méthode propre à `GcsStorage` dans la vraie implémentation, absente du port
générique `Storage`).

Choix documentés pour l'implémentation (pas encore écrite) :
- `ApiDeps` et `create_app` vivent dans `delonghi.api.app` ; `ApiDeps` est un
  dataclass avec les champs `state_store`, `storage`, `clock`, `verifier`.
- `Identity` et le protocole `TokenVerifier` vivent dans `delonghi.api.auth`.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import UTC, datetime

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from delonghi.core.models import Book, User
from delonghi.core.models.enums import DocumentState, RightsLevel, Role
from tests.fakes import (
    FakeClock,
    FakeEventPublisher,
    FakePdfReader,
    FakeStateStore,
    FakeStorage,
    FakeUsageLedger,
)


@dataclass
class FakeTokenVerifier:
    """Faux `TokenVerifier` (QA-06) : accepte uniquement les jetons de la forme
    `valid:<uid>:<email>` (email facultatif : `valid:<uid>:`) ; rejette tout le
    reste en levant `ValueError`, comme le ferait un jeton Firebase invalide une
    fois l'erreur attrapée par la dépendance d'authentification de
    `delonghi.api.auth`."""

    def verify(self, token: str):  # type: ignore[no-untyped-def]
        from delonghi.api.auth import Identity

        if not token.startswith("valid:"):
            raise ValueError("invalid token")
        parts = token.split(":", 2)
        if len(parts) < 2 or not parts[1]:
            raise ValueError("invalid token")
        uid = parts[1]
        email = parts[2] if len(parts) > 2 and parts[2] else None
        return Identity(uid=uid, email=email)


class FakeSignedStorage(FakeStorage):
    """`FakeStorage` étendu avec `signed_url`, à l'image de ce que
    `delonghi.adapters.gcp.storage.GcsStorage` devra exposer en plus du port
    générique `Storage` (qui n'a pas cette méthode)."""

    def signed_url(self, path: str, *, method: str = "GET") -> str:
        return f"https://storage.example.invalid/{path}?method={method}"


@pytest.fixture
def fake_verifier() -> FakeTokenVerifier:
    return FakeTokenVerifier()


@pytest.fixture
def fake_state_store() -> FakeStateStore:
    return FakeStateStore()


@pytest.fixture
def fake_clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def fake_storage() -> FakeSignedStorage:
    return FakeSignedStorage()


@pytest.fixture
def fake_event_publisher() -> FakeEventPublisher:
    return FakeEventPublisher()


@pytest.fixture
def fake_usage_ledger() -> FakeUsageLedger:
    return FakeUsageLedger()


@pytest.fixture
def fake_pdf_reader() -> FakePdfReader:
    """PDF sans titre XMP par défaut : le slug vient alors du nom de fichier (NAM-02)."""
    return FakePdfReader()


@pytest.fixture
def api_deps(  # type: ignore[no-untyped-def]
    fake_state_store,
    fake_storage,
    fake_clock,
    fake_verifier,
    fake_event_publisher,
    fake_usage_ledger,
    fake_pdf_reader,
):
    """`ApiDeps` avec tous les ports injectés.

    T-043 ajoute `event_publisher` (ARCH-40, publication des événements),
    `usage_ledger` (NFR-41, coûts du tableau de bord) et `pdf_reader` (NAM-02,
    lecture du seul titre XMP pour calculer le même slug que P0) aux champs de T-042.
    """
    from delonghi.api.app import ApiDeps

    return ApiDeps(
        state_store=fake_state_store,
        storage=fake_storage,
        clock=fake_clock,
        verifier=fake_verifier,
        event_publisher=fake_event_publisher,
        usage_ledger=fake_usage_ledger,
        pdf_reader=fake_pdf_reader,
    )


@pytest.fixture
def app(api_deps) -> FastAPI:  # type: ignore[no-untyped-def]
    from delonghi.api.app import create_app

    return create_app(api_deps)


@pytest.fixture
def client(app: FastAPI) -> TestClient:
    return TestClient(app)


def auth_header(uid: str, email: str | None = None) -> dict[str, str]:
    """Construit l'en-tête `Authorization` reconnu par `FakeTokenVerifier`."""
    token = f"valid:{uid}:{email or ''}"
    return {"Authorization": f"Bearer {token}"}


NOW = datetime(2026, 1, 5, 12, 0, tzinfo=UTC)
"""Instant par défaut de `FakeClock` dans les tests de l'API."""


def register_user(state_store: FakeStateStore, uid: str, role: Role = Role.TESTER) -> User:
    """Enregistre un utilisateur avec son rôle (la route ne le créerait qu'en `tester`)."""
    user = User(id=uid, email=f"{uid}@example.test", display_name=uid, role=role, created_at=NOW)
    state_store.save_user(user)
    return user


def register_book(
    state_store: FakeStateStore,
    slug: str,
    owner_id: str,
    *,
    state: DocumentState = DocumentState.ANALYSIS_PENDING,
    **extra: object,
) -> Book:
    """Enregistre un document appartenant à `owner_id`, `copyrighted` et non démo."""
    book = Book(
        slug=slug,
        sha256="a" * 64,
        original_filename=f"{slug}.pdf",
        owner_id=owner_id,
        rights_level=RightsLevel.COPYRIGHTED,
        state=state,
        **extra,  # type: ignore[arg-type]
    )
    state_store.save_book(book)
    return book


def upload(storage: FakeStorage, name: str = "upload-1.pdf", data: bytes = b"%PDF-1.7 fake") -> str:
    """Dépose un PDF téléversé dans le stockage et renvoie son `upload_uri`."""
    uri = f"uploads/{name}"
    storage.write(uri, data)
    return uri


def expected_slug(filename: str, data: bytes = b"%PDF-1.7 fake") -> str:
    """Slug que la route DOIT calculer (NAM-01) depuis le nom d'origine et les octets lus."""
    from delonghi.core.naming import make_slug

    return make_slug(filename=filename, sha256=hashlib.sha256(data).hexdigest())
