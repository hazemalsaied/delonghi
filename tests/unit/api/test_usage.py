"""Vérifie USE-05, ROLE-13 : `GET /books/{slug}/usage` renvoie le registre de
consommation agrégé du document (`Book.usage_summary`), accessible dès le rôle
`tester` pour ses propres documents.

Convention retenue pour l'implémentation (route non encore écrite) : réponse 200
avec `UsageSummary` sérialisé (`total`, `by_step`, `by_model`).
"""

from __future__ import annotations

from fastapi.testclient import TestClient

from delonghi.core.models import UsageSummary, UsageTotals
from delonghi.core.models.enums import Role
from tests.fakes import FakeStateStore
from tests.unit.api.conftest import auth_header, register_book, register_user

SLUG = "livre-11111111"


def _summary() -> UsageSummary:
    return UsageSummary(
        total=UsageTotals(calls=3, input_tokens=1000, output_tokens=200, cost_usd=0.25),
        by_step={"P9": UsageTotals(calls=2, input_tokens=900, output_tokens=180, cost_usd=0.2)},
        by_model={
            "deepseek/deepseek-v4-pro": UsageTotals(
                calls=2, input_tokens=900, output_tokens=180, cost_usd=0.2
            )
        },
    )


def test_usage_returns_the_aggregated_summary(
    client: TestClient, fake_state_store: FakeStateStore
) -> None:
    """Vérifie USE-05 : le registre du document est renvoyé agrégé par étape et par modèle."""
    register_user(fake_state_store, "owner-1")
    register_book(fake_state_store, SLUG, "owner-1", usage_summary=_summary())

    response = client.get(f"/books/{SLUG}/usage", headers=auth_header("owner-1"))

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["total"]["calls"] == 3
    assert body["total"]["cost_usd"] == 0.25
    assert body["by_step"]["P9"]["cost_usd"] == 0.2
    assert body["by_model"]["deepseek/deepseek-v4-pro"]["calls"] == 2


def test_usage_of_another_users_document_is_not_found(
    client: TestClient, fake_state_store: FakeStateStore
) -> None:
    """Vérifie ROLE-13 : le registre d'un document d'un autre utilisateur est introuvable (404)."""
    register_user(fake_state_store, "owner-1")
    register_user(fake_state_store, "owner-2")
    register_book(fake_state_store, SLUG, "owner-2", usage_summary=_summary())

    response = client.get(f"/books/{SLUG}/usage", headers=auth_header("owner-1"))

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "DOCUMENT_NOT_FOUND"


def test_usage_of_any_document_is_visible_to_an_admin(
    client: TestClient, fake_state_store: FakeStateStore
) -> None:
    """Vérifie ROLE-13 : un `admin` consulte le registre de n'importe quel document."""
    register_user(fake_state_store, "owner-2")
    register_user(fake_state_store, "root", Role.ADMIN)
    register_book(fake_state_store, SLUG, "owner-2", usage_summary=_summary())

    response = client.get(f"/books/{SLUG}/usage", headers=auth_header("root"))

    assert response.status_code == 200, response.text
