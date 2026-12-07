"""Vérifie API-05 : toutes les erreurs de l'API suivent le format unique
`{"error": {"code": str, "message": str, "details": object}}`, y compris les
erreurs d'authentification (401), de permission (403), de document non trouvé
(404, `DocumentNotFoundError` de `delonghi.core.errors`) et de validation
Pydantic/FastAPI (422) — jamais le format par défaut de FastAPI."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from fastapi.testclient import TestClient

from delonghi.core.models import User
from delonghi.core.models.enums import Role
from tests.fakes import FakeStateStore
from tests.unit.api.conftest import auth_header

NOW = datetime(2026, 1, 5, 12, 0, tzinfo=UTC)


def _assert_error_shape(body: dict[str, Any]) -> None:
    assert set(body.keys()) == {"error"}
    error = body["error"]
    assert isinstance(error["code"], str) and error["code"]
    assert isinstance(error["message"], str) and error["message"]
    assert "details" in error


def test_401_error_shape(client: TestClient) -> None:
    """Vérifie API-05 : une erreur 401 suit le format {error: {code, message, details}}."""
    response = client.get("/me")
    assert response.status_code == 401
    _assert_error_shape(response.json())


def test_403_error_shape(client: TestClient, fake_state_store: FakeStateStore) -> None:
    """Vérifie API-05 : une erreur 403 suit le format {error: {code, message, details}}."""
    fake_state_store.save_user(
        User(
            id="u-1", email="u-1@example.test", display_name="u-1", role=Role.TESTER, created_at=NOW
        )
    )
    response = client.get("/admin/users", headers=auth_header("u-1"))
    assert response.status_code == 403
    _assert_error_shape(response.json())


def test_404_error_shape(client: TestClient, fake_state_store: FakeStateStore) -> None:
    """Vérifie API-05 : une erreur 404 (`DocumentNotFoundError` mappée) suit le format {error: {code, message, details}}."""
    fake_state_store.save_user(
        User(
            id="u-1", email="u-1@example.test", display_name="u-1", role=Role.TESTER, created_at=NOW
        )
    )
    response = client.get("/books/absent-00000000", headers=auth_header("u-1"))
    assert response.status_code == 404
    _assert_error_shape(response.json())


def test_422_error_shape(client: TestClient, fake_state_store: FakeStateStore) -> None:
    """Vérifie API-05 : une erreur 422 de validation FastAPI/Pydantic suit le même format, pas celui par défaut de FastAPI."""
    fake_state_store.save_user(
        User(
            id="u-1", email="u-1@example.test", display_name="u-1", role=Role.TESTER, created_at=NOW
        )
    )
    response = client.post("/uploads", json={"filename": 123}, headers=auth_header("u-1"))
    assert response.status_code == 422
    _assert_error_shape(response.json())
