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

from dataclasses import dataclass

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from tests.fakes import FakeClock, FakeStateStore, FakeStorage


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
def api_deps(fake_state_store, fake_storage, fake_clock, fake_verifier):  # type: ignore[no-untyped-def]
    from delonghi.api.app import ApiDeps

    return ApiDeps(
        state_store=fake_state_store,
        storage=fake_storage,
        clock=fake_clock,
        verifier=fake_verifier,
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
