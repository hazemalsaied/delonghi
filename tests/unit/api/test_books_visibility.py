"""Vérifie ROLE-13, NFR-30, NFR-31 : un utilisateur ne voit que ses propres
documents et les documents de démonstration visibles (`is_demo=True` et
`rights_level` `public_domain`/`licensed`) ; un `admin` voit tout ; un document
`copyrighted` non démo n'est visible qu'à son propriétaire et à l'admin."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi.testclient import TestClient

from delonghi.core.models import Book, User
from delonghi.core.models.enums import RightsLevel, Role
from tests.fakes import FakeStateStore
from tests.unit.api.conftest import auth_header

NOW = datetime(2026, 1, 5, 12, 0, tzinfo=UTC)


def _user(state_store: FakeStateStore, uid: str, role: Role = Role.TESTER) -> None:
    state_store.save_user(
        User(id=uid, email=f"{uid}@example.test", display_name=uid, role=role, created_at=NOW)
    )


def _book(
    state_store: FakeStateStore,
    slug: str,
    owner_id: str,
    *,
    is_demo: bool = False,
    rights_level: RightsLevel = RightsLevel.COPYRIGHTED,
) -> None:
    state_store.save_book(
        Book(
            slug=slug,
            sha256="a" * 64,
            original_filename=f"{slug}.pdf",
            owner_id=owner_id,
            is_demo=is_demo,
            rights_level=rights_level,
        )
    )


def test_tester_sees_only_own_and_demo_books(
    client: TestClient, fake_state_store: FakeStateStore
) -> None:
    """Vérifie ROLE-13, NFR-30 : /books ne renvoie que les documents du tester et les démos public_domain/licensed."""
    _user(fake_state_store, "owner-1")
    _user(fake_state_store, "owner-2")
    _book(fake_state_store, "mine-11111111", "owner-1")
    _book(fake_state_store, "other-22222222", "owner-2")
    _book(
        fake_state_store,
        "demo-public-33333333",
        "owner-2",
        is_demo=True,
        rights_level=RightsLevel.PUBLIC_DOMAIN,
    )
    _book(
        fake_state_store,
        "demo-copyright-44444444",
        "owner-2",
        is_demo=True,
        rights_level=RightsLevel.COPYRIGHTED,
    )

    response = client.get("/books", headers=auth_header("owner-1"))

    assert response.status_code == 200
    slugs = {b["slug"] for b in response.json()}
    assert slugs == {"mine-11111111", "demo-public-33333333"}


def test_books_are_sorted_by_slug(client: TestClient, fake_state_store: FakeStateStore) -> None:
    """Vérifie ROLE-13 : /books trie les documents visibles par `slug`."""
    _user(fake_state_store, "owner-1")
    _book(fake_state_store, "zeta-11111111", "owner-1")
    _book(fake_state_store, "alpha-22222222", "owner-1")

    response = client.get("/books", headers=auth_header("owner-1"))

    slugs = [b["slug"] for b in response.json()]
    assert slugs == sorted(slugs)


def test_admin_sees_every_book(client: TestClient, fake_state_store: FakeStateStore) -> None:
    """Vérifie ROLE-13 : un admin voit tous les documents, y compris les documents privés d'autrui."""
    _user(fake_state_store, "owner-1")
    _user(fake_state_store, "root", Role.ADMIN)
    _book(fake_state_store, "mine-11111111", "owner-1")

    response = client.get("/books", headers=auth_header("root"))

    slugs = {b["slug"] for b in response.json()}
    assert "mine-11111111" in slugs


def test_tester_cannot_fetch_another_users_private_book(
    client: TestClient, fake_state_store: FakeStateStore
) -> None:
    """Vérifie ROLE-13, NFR-31 : un document copyrighted non démo d'un autre utilisateur est introuvable (404), pas 403, pour ne pas révéler son existence."""
    _user(fake_state_store, "owner-1")
    _user(fake_state_store, "owner-2")
    _book(fake_state_store, "private-55555555", "owner-2")

    response = client.get("/books/private-55555555", headers=auth_header("owner-1"))

    assert response.status_code == 404


def test_owner_can_fetch_own_private_book(
    client: TestClient, fake_state_store: FakeStateStore
) -> None:
    """Vérifie NFR-31 : le propriétaire d'un document copyrighted non démo peut le consulter."""
    _user(fake_state_store, "owner-1")
    _book(fake_state_store, "private-66666666", "owner-1")

    response = client.get("/books/private-66666666", headers=auth_header("owner-1"))

    assert response.status_code == 200
    assert response.json()["slug"] == "private-66666666"


def test_admin_can_fetch_any_private_book(
    client: TestClient, fake_state_store: FakeStateStore
) -> None:
    """Vérifie NFR-31 : l'admin peut consulter un document copyrighted non démo appartenant à un autre utilisateur."""
    _user(fake_state_store, "owner-2")
    _user(fake_state_store, "root", Role.ADMIN)
    _book(fake_state_store, "private-77777777", "owner-2")

    response = client.get("/books/private-77777777", headers=auth_header("root"))

    assert response.status_code == 200


def test_demo_copyrighted_book_not_visible_to_non_owner(
    client: TestClient, fake_state_store: FakeStateStore
) -> None:
    """Vérifie NFR-30 : un document de démo copyrighted n'est pas visible à un non-propriétaire (seuls public_domain/licensed sont visibles en démo)."""
    _user(fake_state_store, "owner-1")
    _user(fake_state_store, "owner-2")
    _book(
        fake_state_store,
        "demo-copyright-88888888",
        "owner-2",
        is_demo=True,
        rights_level=RightsLevel.COPYRIGHTED,
    )

    response = client.get("/books/demo-copyright-88888888", headers=auth_header("owner-1"))

    assert response.status_code == 404


def test_missing_book_is_404(client: TestClient, fake_state_store: FakeStateStore) -> None:
    """Vérifie ROLE-13 : un slug absent renvoie 404, comme un document interdit (même traitement, pour ne pas révéler l'existence)."""
    _user(fake_state_store, "owner-1")

    response = client.get("/books/does-not-exist-99999999", headers=auth_header("owner-1"))

    assert response.status_code == 404
