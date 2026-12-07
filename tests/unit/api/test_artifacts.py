"""Vérifie NFR-20, ROLE-13 : `GET /books/{slug}/artifacts` liste les artefacts du
document et renvoie une URL signée par artefact.

Convention retenue pour l'implémentation (route non encore écrite) : réponse 200
avec `[{"path": str, "signed_url": str}, …]`, triée par `path`.
"""

from __future__ import annotations

from fastapi.testclient import TestClient

from delonghi.core import paths
from delonghi.core.models.enums import Role
from tests.fakes import FakeStateStore
from tests.unit.api.conftest import FakeSignedStorage, auth_header, register_book, register_user

SLUG = "livre-11111111"
OTHER_SLUG = "autre-22222222"


def _artifacts(storage: FakeSignedStorage) -> list[str]:
    written = [
        paths.book_json(SLUG),
        paths.step_file(SLUG, 1, "P6", "toc.json"),
        paths.step_file(SLUG, 1, "P13", "export.json"),
    ]
    for path in written:
        storage.write(path, b"{}")
    storage.write(paths.book_json(OTHER_SLUG), b"{}")
    return sorted(written)


def test_artifacts_are_listed_with_signed_urls(
    client: TestClient, fake_state_store: FakeStateStore, fake_storage: FakeSignedStorage
) -> None:
    """Vérifie NFR-20 : chaque artefact du document est renvoyé avec l'URL signée produite par le stockage."""
    register_user(fake_state_store, "owner-1")
    register_book(fake_state_store, SLUG, "owner-1")
    expected = _artifacts(fake_storage)

    response = client.get(f"/books/{SLUG}/artifacts", headers=auth_header("owner-1"))

    assert response.status_code == 200, response.text
    body = response.json()
    assert [item["path"] for item in body] == expected
    assert [item["signed_url"] for item in body] == [
        fake_storage.signed_url(path) for path in expected
    ]


def test_artifacts_are_limited_to_the_documents_prefix(
    client: TestClient, fake_state_store: FakeStateStore, fake_storage: FakeSignedStorage
) -> None:
    """Vérifie NFR-20, ROLE-13 : seuls les artefacts sous le préfixe du document demandé sont listés."""
    register_user(fake_state_store, "owner-1")
    register_book(fake_state_store, SLUG, "owner-1")
    register_book(fake_state_store, OTHER_SLUG, "owner-1")
    _artifacts(fake_storage)

    response = client.get(f"/books/{SLUG}/artifacts", headers=auth_header("owner-1"))

    assert response.status_code == 200, response.text
    assert all(item["path"].startswith(paths.document_dir(SLUG)) for item in response.json())


def test_artifacts_of_another_users_document_are_not_found(
    client: TestClient, fake_state_store: FakeStateStore, fake_storage: FakeSignedStorage
) -> None:
    """Vérifie ROLE-13 : les artefacts d'un document d'un autre utilisateur sont introuvables (404), aucune URL signée n'est délivrée."""
    register_user(fake_state_store, "owner-1")
    register_user(fake_state_store, "owner-2")
    register_book(fake_state_store, SLUG, "owner-2")
    _artifacts(fake_storage)

    response = client.get(f"/books/{SLUG}/artifacts", headers=auth_header("owner-1"))

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "DOCUMENT_NOT_FOUND"
    assert "signed_url" not in response.text


def test_artifacts_of_any_document_are_visible_to_an_admin(
    client: TestClient, fake_state_store: FakeStateStore, fake_storage: FakeSignedStorage
) -> None:
    """Vérifie ROLE-13 : un `admin` liste les artefacts de n'importe quel document."""
    register_user(fake_state_store, "owner-2")
    register_user(fake_state_store, "root", Role.ADMIN)
    register_book(fake_state_store, SLUG, "owner-2")
    _artifacts(fake_storage)

    response = client.get(f"/books/{SLUG}/artifacts", headers=auth_header("root"))

    assert response.status_code == 200, response.text
    assert response.json() != []
