"""Reading a document's produced content: summaries, chunks and exports (§12).

Three read routes with one thing in common: what they return was written by a step into
`Storage`, not kept in the `StateStore`. The chunks are the clearest case (P12-08: the
state store keeps only their number and the path of their file), and the exports are
handed over as signed URLs rather than bytes (NFR-20) — an export of a six-hundred-page
book has no business travelling through the API.
"""

from __future__ import annotations

import base64
import binascii
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from delonghi.api.auth import get_deps
from delonghi.api.permissions import require_role
from delonghi.api.routes.books import visible_book
from delonghi.core.errors import ArtifactNotFoundError
from delonghi.core.models import Book, Chunk, Summary, User
from delonghi.core.models.enums import Role
from delonghi.core.paths import step_file

router = APIRouter(tags=["content"])

ExportFormat = Literal["json", "jsonl", "markdown", "tei"]

EXPORT_FILES: dict[str, str] = {
    "json": "book.json",
    "jsonl": "chunks.jsonl",
    "markdown": "book.md",
    "tei": "book.tei.xml",
}
"""The artifact P13 writes for each format of P13-01."""

DEFAULT_CHUNK_PAGE = 50
MAX_CHUNK_PAGE = 200


class ChunkPage(BaseModel):
    items: list[Chunk]
    next_cursor: str | None = None


class ExportLink(BaseModel):
    format: str
    path: str
    signed_url: str


def _read(deps: Any, path: str) -> bytes:
    """Storage read turned into the 404 of API-05, whatever the adapter raises.

    A local file system raises `FileNotFoundError`, the in-memory fake a `KeyError`,
    and Cloud Storage its own error; none of them is a 500 — the artifact simply is not
    there yet.
    """
    try:
        return bytes(deps.storage.read(path))
    except (FileNotFoundError, KeyError) as error:
        raise ArtifactNotFoundError(f"no artifact at {path!r}") from error


def _encode_cursor(offset: int) -> str:
    """An opaque cursor, so no client does arithmetic on it.

    It is an offset into the chunk file, which is safe because the artifact of a given
    version never changes: P12 writes it once, and a new ingestion writes a new version
    under its own path (§6).
    """
    return base64.urlsafe_b64encode(str(offset).encode()).decode()


def _decode_cursor(cursor: str | None) -> int:
    if cursor is None:
        return 0
    try:
        offset = int(base64.urlsafe_b64decode(cursor.encode()).decode())
    except (ValueError, binascii.Error) as error:
        raise ArtifactNotFoundError(f"unusable cursor: {cursor!r}") from error
    return max(offset, 0)


@router.get("/books/{slug}/summaries")
def list_summaries(
    slug: str,
    user: User = Depends(require_role(Role.TESTER)),
    deps: Any = Depends(get_deps),
) -> list[Summary]:
    """§12: the summaries of the document, as P9 recorded them."""
    book: Book = visible_book(deps, slug, user)
    return list(book.summaries)


@router.get("/books/{slug}/chunks")
def list_chunks(
    slug: str,
    limit: Annotated[int, Query(ge=1, le=MAX_CHUNK_PAGE)] = DEFAULT_CHUNK_PAGE,
    cursor: str | None = None,
    user: User = Depends(require_role(Role.TESTER)),
    deps: Any = Depends(get_deps),
) -> ChunkPage:
    """P12-08: one page of chunks, read from the JSONL artifact, cursor-paginated.

    There is no index to query: `Book` holds only `chunk_count` and `chunks_uri`, so
    the route reads the file. A document whose chunks were never produced, or whose
    artifact is gone, answers 404 rather than an empty page — an empty page would read
    as "this document has no chunks", which is a different statement.
    """
    book = visible_book(deps, slug, user)
    if not book.chunks_uri:
        raise ArtifactNotFoundError(f"document {slug!r} has no chunks")

    lines = [line for line in _read(deps, book.chunks_uri).decode("utf-8").splitlines() if line]
    offset = _decode_cursor(cursor)
    window = lines[offset : offset + limit]
    consumed = offset + len(window)
    return ChunkPage(
        items=[Chunk.model_validate_json(line) for line in window],
        next_cursor=_encode_cursor(consumed) if consumed < len(lines) else None,
    )


@router.get("/books/{slug}/exports/{export_format}")
def get_export(
    slug: str,
    export_format: ExportFormat,
    user: User = Depends(require_role(Role.TESTER)),
    deps: Any = Depends(get_deps),
) -> ExportLink:
    """P13-01, NFR-20: a time-limited signed URL for one export, never its bytes.

    A format that was not enabled for this document has no artifact, and answers 404:
    a URL pointing at nothing would fail later, in the browser, with nothing to explain
    why.
    """
    book = visible_book(deps, slug, user)
    path = step_file(book.slug, book.current_version, "P13", EXPORT_FILES[export_format])
    _read(deps, path)
    return ExportLink(format=export_format, path=path, signed_url=deps.storage.signed_url(path))
