"""Vérifie ROLE-05, ROLE-13, P11-04, API-03 : le CRUD des profils de traduction.

Conventions retenues pour l'implémentation (route non encore écrite) :
- `GET /translation-profiles` : 200, profils de l'appelant **et** profils `shared` ;
- `POST /translation-profiles` : 201, `owner` forcé à l'appelant, `id` du corps
  honoré s'il est fourni ;
- `GET`/`PATCH`/`DELETE /translation-profiles/{id}` : 200 (pour `DELETE`, corps
  `{"deleted": id}` plutôt qu'un 204 sans corps).
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from delonghi.core.models import TranslationProfile
from delonghi.core.models.enums import Role
from tests.fakes import FakeStateStore
from tests.unit.api.conftest import auth_header, register_user


def _profile(
    fake_state_store: FakeStateStore,
    profile_id: str,
    owner: str,
    *,
    shared: bool = False,
) -> TranslationProfile:
    profile = TranslationProfile(
        id=profile_id,
        name=profile_id,
        owner=owner,
        shared=shared,
        instructions="style sobre",
        model="strong",
    )
    fake_state_store.save_translation_profile(profile)
    return profile


def test_list_returns_own_and_shared_profiles(
    client: TestClient, fake_state_store: FakeStateStore
) -> None:
    """Vérifie ROLE-05, P11-04 : la liste renvoie les profils de l'appelant et les profils partagés, pas ceux des autres utilisateurs."""
    register_user(fake_state_store, "owner-1", Role.ONESHOT)
    _profile(fake_state_store, "mien", "owner-1")
    _profile(fake_state_store, "autre", "owner-2")
    _profile(fake_state_store, "partage", "root", shared=True)

    response = client.get("/translation-profiles", headers=auth_header("owner-1"))

    assert response.status_code == 200, response.text
    assert {item["id"] for item in response.json()} == {"mien", "partage"}


def test_create_forces_the_owner_to_the_caller(
    client: TestClient, fake_state_store: FakeStateStore
) -> None:
    """Vérifie ROLE-05, P11-04 : la création enregistre l'appelant comme `owner`, même si le corps désigne un autre propriétaire."""
    register_user(fake_state_store, "owner-1", Role.ONESHOT)

    response = client.post(
        "/translation-profiles",
        json={"id": "p-1", "name": "mon profil", "model": "strong", "owner": "quelqu-un-dautre"},
        headers=auth_header("owner-1"),
    )

    assert response.status_code == 201, response.text
    profile = fake_state_store.get_translation_profile("p-1")
    assert profile is not None
    assert profile.owner == "owner-1"
    assert profile.shared is False


@pytest.mark.parametrize(
    "role,expected",
    [(Role.TESTER, 403), (Role.ONESHOT, 201), (Role.BATCH, 201), (Role.ADMIN, 201)],
)
def test_create_requires_oneshot(
    client: TestClient, fake_state_store: FakeStateStore, role: Role, expected: int
) -> None:
    """Vérifie API-03 : gérer ses profils de traduction est réservé aux rôles `oneshot` et au-delà (§3.2)."""
    register_user(fake_state_store, "caller", role)

    response = client.post(
        "/translation-profiles",
        json={"id": "p-1", "name": "profil", "model": "strong"},
        headers=auth_header("caller"),
    )

    assert response.status_code == expected, response.text


def test_get_own_profile(client: TestClient, fake_state_store: FakeStateStore) -> None:
    """Vérifie P11-04 : la lecture d'un profil renvoie ses champs (`instructions`, `glossary`, `model`…)."""
    register_user(fake_state_store, "owner-1", Role.ONESHOT)
    _profile(fake_state_store, "p-1", "owner-1")

    response = client.get("/translation-profiles/p-1", headers=auth_header("owner-1"))

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["id"] == "p-1"
    assert body["instructions"] == "style sobre"
    assert body["model"] == "strong"
    assert body["glossary"] == []


def test_get_another_users_profile_is_not_found(
    client: TestClient, fake_state_store: FakeStateStore
) -> None:
    """Vérifie ROLE-13 : le profil non partagé d'un autre utilisateur est introuvable (404)."""
    register_user(fake_state_store, "owner-1", Role.ONESHOT)
    _profile(fake_state_store, "p-1", "owner-2")

    response = client.get("/translation-profiles/p-1", headers=auth_header("owner-1"))

    assert response.status_code == 404
    assert "code" in response.json()["error"]


def test_patch_updates_own_profile(client: TestClient, fake_state_store: FakeStateStore) -> None:
    """Vérifie P11-04 : la modification d'un profil met à jour les champs fournis et conserve les autres."""
    register_user(fake_state_store, "owner-1", Role.ONESHOT)
    _profile(fake_state_store, "p-1", "owner-1")

    response = client.patch(
        "/translation-profiles/p-1",
        json={"instructions": "registre soutenu"},
        headers=auth_header("owner-1"),
    )

    assert response.status_code == 200, response.text
    profile = fake_state_store.get_translation_profile("p-1")
    assert profile is not None
    assert profile.instructions == "registre soutenu"
    assert profile.name == "p-1"
    assert profile.owner == "owner-1"


def test_patch_another_users_profile_is_not_found(
    client: TestClient, fake_state_store: FakeStateStore
) -> None:
    """Vérifie ROLE-13 : un utilisateur ne modifie pas le profil d'un autre (404) et le profil reste intact."""
    register_user(fake_state_store, "owner-1", Role.ONESHOT)
    _profile(fake_state_store, "p-1", "owner-2")

    response = client.patch(
        "/translation-profiles/p-1",
        json={"instructions": "piraté"},
        headers=auth_header("owner-1"),
    )

    assert response.status_code == 404
    assert "code" in response.json()["error"]
    profile = fake_state_store.get_translation_profile("p-1")
    assert profile is not None
    assert profile.instructions == "style sobre"


def test_delete_removes_own_profile(client: TestClient, fake_state_store: FakeStateStore) -> None:
    """Vérifie P11-04 : la suppression retire le profil de l'appelant du `StateStore`."""
    register_user(fake_state_store, "owner-1", Role.ONESHOT)
    _profile(fake_state_store, "p-1", "owner-1")

    response = client.delete("/translation-profiles/p-1", headers=auth_header("owner-1"))

    assert response.status_code == 200, response.text
    assert fake_state_store.get_translation_profile("p-1") is None


def test_delete_another_users_profile_is_not_found(
    client: TestClient, fake_state_store: FakeStateStore
) -> None:
    """Vérifie ROLE-13 : un utilisateur ne supprime pas le profil d'un autre (404), qui reste présent."""
    register_user(fake_state_store, "owner-1", Role.ONESHOT)
    _profile(fake_state_store, "p-1", "owner-2")

    response = client.delete("/translation-profiles/p-1", headers=auth_header("owner-1"))

    assert response.status_code == 404
    assert "code" in response.json()["error"]
    assert fake_state_store.get_translation_profile("p-1") is not None


def test_non_admin_cannot_create_a_shared_profile(
    client: TestClient, fake_state_store: FakeStateStore
) -> None:
    """Vérifie ROLE-05 : seul un `admin` gère les profils partagés ; un `batch` ne peut pas créer un profil `shared`."""
    register_user(fake_state_store, "owner-1", Role.BATCH)

    response = client.post(
        "/translation-profiles",
        json={"id": "p-1", "name": "profil", "model": "strong", "shared": True},
        headers=auth_header("owner-1"),
    )

    assert response.status_code == 403, response.text
    assert fake_state_store.get_translation_profile("p-1") is None


def test_admin_can_create_a_shared_profile(
    client: TestClient, fake_state_store: FakeStateStore
) -> None:
    """Vérifie ROLE-05 : un `admin` crée un profil partagé, visible de tous les utilisateurs."""
    register_user(fake_state_store, "root", Role.ADMIN)

    response = client.post(
        "/translation-profiles",
        json={"id": "p-1", "name": "profil", "model": "strong", "shared": True},
        headers=auth_header("root"),
    )

    assert response.status_code == 201, response.text
    profile = fake_state_store.get_translation_profile("p-1")
    assert profile is not None
    assert profile.shared is True


def test_non_admin_cannot_modify_a_shared_profile(
    client: TestClient, fake_state_store: FakeStateStore
) -> None:
    """Vérifie ROLE-05 : un non-admin ne modifie pas un profil partagé, même visible de lui (403)."""
    register_user(fake_state_store, "owner-1", Role.BATCH)
    _profile(fake_state_store, "p-1", "root", shared=True)

    response = client.patch(
        "/translation-profiles/p-1",
        json={"instructions": "modifié"},
        headers=auth_header("owner-1"),
    )

    assert response.status_code == 403, response.text
    profile = fake_state_store.get_translation_profile("p-1")
    assert profile is not None
    assert profile.instructions == "style sobre"


def test_non_admin_cannot_share_own_profile(
    client: TestClient, fake_state_store: FakeStateStore
) -> None:
    """Vérifie ROLE-05 : un non-admin ne peut pas passer son propre profil en `shared` (403)."""
    register_user(fake_state_store, "owner-1", Role.BATCH)
    _profile(fake_state_store, "p-1", "owner-1")

    response = client.patch(
        "/translation-profiles/p-1", json={"shared": True}, headers=auth_header("owner-1")
    )

    assert response.status_code == 403, response.text
    profile = fake_state_store.get_translation_profile("p-1")
    assert profile is not None
    assert profile.shared is False
