"""Vérifie NFR-30, ROLE-01, ROLE-12 : les routes publiques (`/public/books`,
`/public/books/{slug}`) donnent au `viewer` anonyme un accès en lecture seule
aux documents de démonstration, et ne renvoient que les documents
`is_demo=True` avec `rights_level` `public_domain` ou `licensed`, sans
authentification."""

from __future__ import annotations

from fastapi.testclient import TestClient

from delonghi.core.models import Book
from delonghi.core.models.enums import RightsLevel
from tests.fakes import FakeStateStore


def _book(
    state_store: FakeStateStore,
    slug: str,
    owner_id: str,
    *,
    is_demo: bool,
    rights_level: RightsLevel,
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


def test_public_books_lists_only_visible_demos(
    client: TestClient, fake_state_store: FakeStateStore
) -> None:
    """Vérifie NFR-30, ROLE-01, ROLE-12 : /public/books ne liste, sans jeton, que les démos public_domain/licensed."""
    _book(
        fake_state_store,
        "pd-11111111",
        "owner-1",
        is_demo=True,
        rights_level=RightsLevel.PUBLIC_DOMAIN,
    )
    _book(
        fake_state_store,
        "lic-22222222",
        "owner-1",
        is_demo=True,
        rights_level=RightsLevel.LICENSED,
    )
    _book(
        fake_state_store,
        "cr-33333333",
        "owner-1",
        is_demo=True,
        rights_level=RightsLevel.COPYRIGHTED,
    )
    _book(
        fake_state_store,
        "notdemo-44444444",
        "owner-1",
        is_demo=False,
        rights_level=RightsLevel.PUBLIC_DOMAIN,
    )

    response = client.get("/public/books")

    assert response.status_code == 200
    slugs = {b["slug"] for b in response.json()}
    assert slugs == {"pd-11111111", "lic-22222222"}


def test_public_book_detail_404_for_hidden_document(
    client: TestClient, fake_state_store: FakeStateStore
) -> None:
    """Vérifie NFR-30 : /public/books/{slug} renvoie 404 pour un document de démo copyrighted."""
    _book(
        fake_state_store,
        "cr-55555555",
        "owner-1",
        is_demo=True,
        rights_level=RightsLevel.COPYRIGHTED,
    )

    response = client.get("/public/books/cr-55555555")

    assert response.status_code == 404


def test_public_book_detail_404_for_non_demo_document(
    client: TestClient, fake_state_store: FakeStateStore
) -> None:
    """Vérifie NFR-30 : /public/books/{slug} renvoie 404 pour un document qui n'est pas marqué comme démo."""
    _book(
        fake_state_store,
        "notdemo-66666666",
        "owner-1",
        is_demo=False,
        rights_level=RightsLevel.PUBLIC_DOMAIN,
    )

    response = client.get("/public/books/notdemo-66666666")

    assert response.status_code == 404


def test_public_book_detail_200_for_visible_document(
    client: TestClient, fake_state_store: FakeStateStore
) -> None:
    """Vérifie NFR-30 : /public/books/{slug} renvoie 200 pour un document de démo public_domain, sans jeton."""
    _book(
        fake_state_store,
        "pd-77777777",
        "owner-1",
        is_demo=True,
        rights_level=RightsLevel.PUBLIC_DOMAIN,
    )

    response = client.get("/public/books/pd-77777777")

    assert response.status_code == 200
    assert response.json()["slug"] == "pd-77777777"


def test_public_book_detail_404_for_absent_slug(client: TestClient) -> None:
    """Vérifie NFR-30 : /public/books/{slug} renvoie 404 pour un slug absent."""
    response = client.get("/public/books/absent-88888888")
    assert response.status_code == 404
