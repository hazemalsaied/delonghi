"""`OpenLibrarySource`: the `MetadataSource` port on OpenLibrary (ARCH-25, P3-05, P2-04).

- Records: search API (`/search.json`), by ISBN or by title and author, author names
  included in one request.
- Covers: OpenLibrary Covers (`covers.openlibrary.org`), `default=false` so that a
  missing cover is a 404 rather than a placeholder image.
The edition year is not exposed by the search API in a reliable way: `year` is left empty
and the first publication year is kept in `raw`.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import httpx

from delonghi.core.container import BuildContext
from delonghi.core.errors import ProviderRequestError, TransientError
from delonghi.core.ports import ExternalRecord, MetadataQuery, MetadataSource

SEARCH_URL = "https://openlibrary.org/search.json"
COVER_URL = "https://covers.openlibrary.org/b/isbn/{isbn}-L.jpg"
USER_AGENT = "delonghi/0.1 (book ingestion pipeline)"
FIELDS = "title,subtitle,author_name,publisher,first_publish_year,isbn,language"
TIMEOUT = 20.0
_MARC_TO_ISO = {"fre": "fra", "eng": "eng", "ara": "ara"}


class OpenLibrarySource:
    def __init__(self, client: httpx.Client | None = None) -> None:
        self.client = client or httpx.Client(timeout=TIMEOUT, headers={"User-Agent": USER_AGENT})

    @property
    def name(self) -> str:
        return "openlibrary"

    def lookup(self, query: MetadataQuery) -> list[ExternalRecord]:
        params: dict[str, str] = {"fields": FIELDS, "limit": "3"}
        if query.isbn:
            params["isbn"] = query.isbn
        elif query.title:
            params["title"] = query.title
            if query.authors:
                params["author"] = query.authors[0]
        else:
            return []
        data = self._get(SEARCH_URL, params).json()
        return [self._record(doc) for doc in data.get("docs", [])]

    def cover_image(self, isbn: str) -> bytes | None:
        response = self._get(COVER_URL.format(isbn=isbn), {"default": "false"}, allow_missing=True)
        if response.status_code == 404 or not response.content:
            return None
        return response.content

    def _get(
        self, url: str, params: dict[str, str], *, allow_missing: bool = False
    ) -> httpx.Response:
        try:
            response = self.client.get(url, params=params, follow_redirects=True)
        except httpx.TransportError as exc:
            raise TransientError(f"OpenLibrary unreachable: {exc}") from exc
        if response.status_code == 404 and allow_missing:
            return response
        if response.status_code >= 500 or response.status_code == 429:
            raise TransientError(f"OpenLibrary error {response.status_code}")
        if response.status_code >= 400:
            raise ProviderRequestError(f"OpenLibrary rejected the request ({response.status_code})")
        return response

    @staticmethod
    def _record(doc: dict[str, Any]) -> ExternalRecord:
        languages = [_MARC_TO_ISO.get(code, code) for code in doc.get("language", [])]
        return ExternalRecord(
            source="openlibrary",
            title=doc.get("title"),
            subtitle=doc.get("subtitle"),
            authors=list(doc.get("author_name", [])),
            publisher=(doc.get("publisher") or [None])[0],
            year=None,
            isbn=list(doc.get("isbn", []))[:20],
            language=languages[0] if languages else None,
            raw={"first_publish_year": doc.get("first_publish_year")},
        )


def openlibrary_factory(
    client: httpx.Client | None = None,
) -> Callable[[BuildContext], MetadataSource]:
    """Registry factory for the `openlibrary` metadata source."""

    def factory(ctx: BuildContext) -> MetadataSource:
        return OpenLibrarySource(client)

    return factory
