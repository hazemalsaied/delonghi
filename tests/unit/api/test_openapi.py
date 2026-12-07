"""Vérifie API-01 : l'API est implémentée avec FastAPI et expose sa
spécification OpenAPI à `/openapi.json`."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_openapi_json_is_served(client: TestClient) -> None:
    """Vérifie API-01 : GET /openapi.json répond 200 avec un corps JSON contenant la clé "openapi"."""
    response = client.get("/openapi.json")
    assert response.status_code == 200
    body = response.json()
    assert "openapi" in body
