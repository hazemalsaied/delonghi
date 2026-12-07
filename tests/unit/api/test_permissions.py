"""Vérifie API-03, ROLE-10 : les permissions sont vérifiées selon la matrice du
§3.2, et les rôles sont cumulatifs dans l'ordre
`viewer < tester < oneshot < batch < admin`."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from delonghi.core.models import User
from delonghi.core.models.enums import Role
from tests.fakes import FakeStateStore
from tests.unit.api.conftest import auth_header

NOW = datetime(2026, 1, 5, 12, 0, tzinfo=UTC)


def _register(state_store: FakeStateStore, uid: str, role: Role) -> None:
    state_store.save_user(
        User(id=uid, email=f"{uid}@example.test", display_name=uid, role=role, created_at=NOW)
    )


@pytest.mark.parametrize(
    "role,expected_books_status,expected_admin_status",
    [
        (Role.TESTER, 200, 403),
        (Role.ONESHOT, 200, 403),
        (Role.BATCH, 200, 403),
        (Role.ADMIN, 200, 200),
    ],
)
def test_permission_matrix_per_role(
    client: TestClient,
    fake_state_store: FakeStateStore,
    role: Role,
    expected_books_status: int,
    expected_admin_status: int,
) -> None:
    """Vérifie API-03, ROLE-10 : chaque rôle a les permissions attendues sur /books (minimum tester) et /admin/users (minimum admin)."""
    _register(fake_state_store, "u-1", role)
    headers = auth_header("u-1")
    assert client.get("/books", headers=headers).status_code == expected_books_status
    assert client.get("/admin/users", headers=headers).status_code == expected_admin_status


def test_viewer_without_token_cannot_reach_tester_route(client: TestClient) -> None:
    """Vérifie ROLE-10, API-02 : un `viewer` (non authentifié, pas de jeton) ne peut pas atteindre /books (401)."""
    response = client.get("/books")
    assert response.status_code == 401


def test_admin_keeps_cumulative_access_to_tester_routes(
    client: TestClient, fake_state_store: FakeStateStore
) -> None:
    """Vérifie ROLE-10 : un `admin`, rôle le plus élevé, garde les droits d'un `tester` (cumulatif)."""
    _register(fake_state_store, "u-admin", Role.ADMIN)
    headers = auth_header("u-admin")
    assert client.get("/me", headers=headers).status_code == 200
    assert client.get("/books", headers=headers).status_code == 200
    assert client.get("/admin/users", headers=headers).status_code == 200


def test_oneshot_keeps_cumulative_access_to_tester_routes(
    client: TestClient, fake_state_store: FakeStateStore
) -> None:
    """Vérifie ROLE-10 : un `oneshot` garde les droits d'un `tester` (cumulatif) mais pas ceux d'un `admin`."""
    _register(fake_state_store, "u-oneshot", Role.ONESHOT)
    headers = auth_header("u-oneshot")
    assert client.get("/me", headers=headers).status_code == 200
    assert client.get("/books", headers=headers).status_code == 200
    assert client.get("/admin/users", headers=headers).status_code == 403
