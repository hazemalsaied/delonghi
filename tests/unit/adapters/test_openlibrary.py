"""Tests de l'adaptateur OpenLibrary (ARCH-25, P3-05, P2-04), sans réseau."""

from __future__ import annotations

from typing import Any

import httpx
import pytest

from delonghi.adapters.providers.openlibrary import USER_AGENT, OpenLibrarySource
from delonghi.core.errors import ProviderRequestError, TransientError
from delonghi.core.ports import MetadataQuery, MetadataSource

DOC = {
    "title": "Le Petit Prince",
    "subtitle": "avec des aquarelles de l'auteur",
    "author_name": ["Antoine de Saint-Exupéry"],
    "publisher": ["Gallimard", "Folio"],
    "first_publish_year": 1943,
    "isbn": ["9782070612758", "2070612759"],
    "language": ["fre"],
}


class Server:
    def __init__(self, routes: dict[str, httpx.Response]) -> None:
        self.routes = routes
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return self.routes[request.url.host + request.url.path]


def _source(routes: dict[str, Any]) -> tuple[OpenLibrarySource, Server]:
    server = Server(routes)
    client = httpx.Client(transport=httpx.MockTransport(server), headers={"User-Agent": USER_AGENT})
    return OpenLibrarySource(client), server


def test_adapter_satisfies_port() -> None:
    """Vérifie ARCH-25 : l'adaptateur OpenLibrary implémente `MetadataSource`."""
    source, _ = _source({})
    assert isinstance(source, MetadataSource)
    assert source.name == "openlibrary"


def test_lookup_by_isbn() -> None:
    """Vérifie P3-05 : recherche par ISBN, notice convertie (auteurs, éditeur, langue ISO 639-3)."""
    source, server = _source(
        {"openlibrary.org/search.json": httpx.Response(200, json={"docs": [DOC]})}
    )

    [record] = source.lookup(MetadataQuery(isbn="9782070612758"))

    assert (record.title, record.authors, record.publisher, record.language) == (
        "Le Petit Prince",
        ["Antoine de Saint-Exupéry"],
        "Gallimard",
        "fra",
    )
    assert record.raw == {"first_publish_year": 1943}
    assert server.requests[0].url.params["isbn"] == "9782070612758"
    assert "author_name" in server.requests[0].url.params["fields"]


def test_lookup_by_title_and_author() -> None:
    """Vérifie P3-05 : à défaut d'ISBN, recherche par titre et auteur."""
    source, server = _source(
        {"openlibrary.org/search.json": httpx.Response(200, json={"docs": []})}
    )

    assert source.lookup(MetadataQuery(title="Le Petit Prince", authors=["Saint-Exupéry"])) == []
    params = server.requests[0].url.params
    assert (params["title"], params["author"]) == ("Le Petit Prince", "Saint-Exupéry")
    assert source.lookup(MetadataQuery()) == []


def test_cover_image_and_missing_cover() -> None:
    """Vérifie P2-04 : couverture par ISBN (OpenLibrary Covers), `None` si absente (404)."""
    found, _ = _source(
        {
            "covers.openlibrary.org/b/isbn/9782070612758-L.jpg": httpx.Response(
                200, content=b"\xff\xd8jpeg"
            )
        }
    )
    missing, server = _source(
        {"covers.openlibrary.org/b/isbn/0000000000-L.jpg": httpx.Response(404)}
    )

    assert found.cover_image("9782070612758") == b"\xff\xd8jpeg"
    assert missing.cover_image("0000000000") is None
    assert server.requests[0].url.params["default"] == "false"


@pytest.mark.parametrize("status", [429, 503])
def test_server_errors_are_transient(status: int) -> None:
    """Vérifie ARCH-25 : 429 et 5xx sont typés `TransientError`, une autre 4xx `ProviderRequestError`."""
    source, _ = _source({"openlibrary.org/search.json": httpx.Response(status)})

    with pytest.raises(TransientError):
        source.lookup(MetadataQuery(isbn="9782070612758"))


def test_generic_user_agent() -> None:
    """Vérifie ARCH-25 : le client s'identifie par un User-Agent générique, sans donnée personnelle."""
    source, server = _source(
        {"openlibrary.org/search.json": httpx.Response(200, json={"docs": []})}
    )
    source.lookup(MetadataQuery(isbn="9782070612758"))
    assert server.requests[0].headers["user-agent"] == USER_AGENT
    assert "@" not in USER_AGENT


def test_client_error_is_typed() -> None:
    """Vérifie ARCH-25 : une 4xx (hors 429) lève `PROVIDER_REQUEST_ERROR`."""
    source, _ = _source({"openlibrary.org/search.json": httpx.Response(400)})
    with pytest.raises(ProviderRequestError):
        source.lookup(MetadataQuery(isbn="9782070612758"))
