"""Vérifie API-02, ROLE-12 : les routes publiques ne nécessitent pas de jeton ;
toutes les autres routes exigent un jeton Firebase Authentication valide (ici
simulé par `FakeTokenVerifier`, sans appel réseau, QA-06)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

PROTECTED_ROUTES = ["/me", "/books", "/admin/users"]


def test_public_route_responds_without_token(client: TestClient) -> None:
    """Vérifie API-02, ROLE-12 : /public/books répond sans en-tête Authorization."""
    response = client.get("/public/books")
    assert response.status_code == 200


@pytest.mark.parametrize("path", PROTECTED_ROUTES)
def test_protected_route_requires_token(client: TestClient, path: str) -> None:
    """Vérifie API-02 : une route protégée répond 401 sans en-tête Authorization, au format API-05."""
    response = client.get(path)
    assert response.status_code == 401
    body = response.json()
    assert body["error"]["code"]
    assert isinstance(body["error"]["message"], str)


@pytest.mark.parametrize("path", PROTECTED_ROUTES)
def test_protected_route_rejects_invalid_token(client: TestClient, path: str) -> None:
    """Vérifie API-02 : une route protégée répond 401 avec un jeton invalide (non reconnu par le vérificateur)."""
    response = client.get(path, headers={"Authorization": "Bearer not-a-real-token"})
    assert response.status_code == 401


@pytest.mark.parametrize("path", PROTECTED_ROUTES)
def test_protected_route_rejects_malformed_header(client: TestClient, path: str) -> None:
    """Vérifie API-02 : une route protégée répond 401 si l'en-tête Authorization est mal formé (sans schéma Bearer)."""
    response = client.get(path, headers={"Authorization": "not-bearer-scheme"})
    assert response.status_code == 401
