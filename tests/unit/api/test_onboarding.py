"""Vérifie ROLE-02, ROLE-11 : l'authentification se fait par jeton Firebase
(ici simulé) et tout nouvel inscrit, absent du `StateStore`, est créé
automatiquement avec le rôle `tester`."""

from __future__ import annotations

from fastapi.testclient import TestClient

from delonghi.core.models.enums import Role
from tests.fakes import FakeStateStore
from tests.unit.api.conftest import auth_header


def test_first_login_creates_a_tester_user(
    client: TestClient, fake_state_store: FakeStateStore
) -> None:
    """Vérifie ROLE-02, ROLE-11 : la première connexion crée un `User` avec `role=tester` dans le `StateStore`."""
    assert fake_state_store.get_user("new-uid") is None

    response = client.get("/me", headers=auth_header("new-uid", "new@example.test"))

    assert response.status_code == 200
    body = response.json()
    assert body["role"] == "tester"

    stored = fake_state_store.get_user("new-uid")
    assert stored is not None
    assert stored.role.value == "tester"
    assert stored.email == "new@example.test"


def test_second_login_does_not_reset_an_existing_role(
    client: TestClient, fake_state_store: FakeStateStore
) -> None:
    """Vérifie ROLE-02 : un utilisateur déjà connu n'est pas recréé ni rétrogradé à `tester` à chaque connexion."""
    client.get("/me", headers=auth_header("repeat-uid", "repeat@example.test"))
    stored = fake_state_store.get_user("repeat-uid")
    assert stored is not None
    stored.role = Role.ADMIN
    fake_state_store.save_user(stored)

    response = client.get("/me", headers=auth_header("repeat-uid", "repeat@example.test"))

    assert response.status_code == 200
    assert response.json()["role"] == "admin"


def test_me_exposes_required_fields(client: TestClient) -> None:
    """Vérifie ROLE-02 : /me renvoie au moins id, email, role et quotas."""
    response = client.get("/me", headers=auth_header("someone", "someone@example.test"))
    body = response.json()
    for key in ("id", "email", "role", "quotas"):
        assert key in body
