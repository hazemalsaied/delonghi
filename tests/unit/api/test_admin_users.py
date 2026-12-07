"""Vérifie ROLE-05 : gestion des utilisateurs, rôles et quotas par l'admin
(`GET /admin/users`, `PATCH /admin/users/{id}`), au-delà du simple code HTTP de
la matrice de permissions (déjà couverte par `test_permissions.py`)."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi.testclient import TestClient

from delonghi.core.models import Quotas, User
from delonghi.core.models.enums import Role
from tests.fakes import FakeStateStore
from tests.unit.api.conftest import auth_header

NOW = datetime(2026, 1, 5, 12, 0, tzinfo=UTC)


def _user(state_store: FakeStateStore, uid: str, role: Role = Role.TESTER) -> None:
    state_store.save_user(
        User(id=uid, email=f"{uid}@example.test", display_name=uid, role=role, created_at=NOW)
    )


def test_list_users_returns_every_registered_user(
    client: TestClient, fake_state_store: FakeStateStore
) -> None:
    """Vérifie ROLE-05 : GET /admin/users renvoie la liste réelle des utilisateurs enregistrés."""
    _user(fake_state_store, "root", Role.ADMIN)
    _user(fake_state_store, "u-1")
    _user(fake_state_store, "u-2", Role.ONESHOT)

    response = client.get("/admin/users", headers=auth_header("root"))

    assert response.status_code == 200
    ids = {u["id"] for u in response.json()}
    assert ids == {"root", "u-1", "u-2"}


def test_update_user_applies_only_the_submitted_fields(
    client: TestClient, fake_state_store: FakeStateStore
) -> None:
    """Vérifie ROLE-05 : PATCH /admin/users/{id} applique une mise à jour partielle (rôle seul, quotas conservés)."""
    _user(fake_state_store, "root", Role.ADMIN)
    _user(fake_state_store, "u-1")
    fake_state_store.save_user(
        fake_state_store.get_user("u-1").model_copy(update={"quotas": Quotas(pages_per_month=100)})
    )

    response = client.patch("/admin/users/u-1", json={"role": "batch"}, headers=auth_header("root"))

    assert response.status_code == 200
    body = response.json()
    assert body["role"] == "batch"
    assert body["quotas"]["pages_per_month"] == 100

    stored = fake_state_store.get_user("u-1")
    assert stored is not None
    assert stored.role is Role.BATCH
    assert stored.quotas.pages_per_month == 100


def test_update_user_can_disable_an_account(
    client: TestClient, fake_state_store: FakeStateStore
) -> None:
    """Vérifie ROLE-05 : PATCH /admin/users/{id} peut désactiver un compte (`disabled`)."""
    _user(fake_state_store, "root", Role.ADMIN)
    _user(fake_state_store, "u-1")

    response = client.patch(
        "/admin/users/u-1", json={"disabled": True}, headers=auth_header("root")
    )

    assert response.status_code == 200
    assert response.json()["disabled"] is True


def test_update_missing_user_returns_404_with_user_not_found_code(
    client: TestClient, fake_state_store: FakeStateStore
) -> None:
    """Vérifie ROLE-05, API-05 : PATCH /admin/users/{id} sur un id absent renvoie 404 `USER_NOT_FOUND`, pas `DOCUMENT_NOT_FOUND`."""
    _user(fake_state_store, "root", Role.ADMIN)

    response = client.patch(
        "/admin/users/absent", json={"role": "admin"}, headers=auth_header("root")
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "USER_NOT_FOUND"
