"""Vérifie API-02, API-03, ROLE-10 pour `POST /uploads` (rôle minimal
`tester`) et documente l'usage attendu de `Storage.signed_url`.

Note pour l'implémentation : le port générique `Storage`
(`delonghi.core.ports.storage`) n'a pas de méthode `signed_url` ; ce sera une
méthode supplémentaire propre à `GcsStorage`
(`delonghi.adapters.gcp.storage`), qui devra accepter un paramètre `method`
(aujourd'hui seulement `expires_in`), et `GcsStorage._blob` devra accepter les
chemins sous `uploads/` en plus de `runs/` (aujourd'hui limité à `runs/`) —
changements hors périmètre de ce ticket de tests, mais nécessaires à
l'implémentation réelle."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi.testclient import TestClient

from delonghi.core.models import User
from delonghi.core.models.enums import Role
from tests.fakes import FakeStateStore
from tests.unit.api.conftest import auth_header

NOW = datetime(2026, 1, 5, 12, 0, tzinfo=UTC)


def test_upload_requires_authentication(client: TestClient) -> None:
    """Vérifie API-02 : /uploads exige un jeton valide."""
    response = client.post("/uploads", json={"filename": "book.pdf"})
    assert response.status_code == 401


def test_upload_returns_a_signed_url_under_a_distinct_prefix(
    client: TestClient, fake_state_store: FakeStateStore
) -> None:
    """Vérifie API-03, ROLE-10 : un `tester` authentifié obtient une URL signée pour un chemin logique sous `uploads/`, distinct de `runs/`."""
    fake_state_store.save_user(
        User(
            id="u-1", email="u-1@example.test", display_name="u-1", role=Role.TESTER, created_at=NOW
        )
    )

    response = client.post("/uploads", json={"filename": "book.pdf"}, headers=auth_header("u-1"))

    assert response.status_code == 200
    body = response.json()
    assert body["upload_uri"].startswith("uploads/")
    assert not body["upload_uri"].startswith("runs/")
    assert body.get("signed_url")
