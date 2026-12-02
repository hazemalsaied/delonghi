"""`json`/`jsonl` exports (P13-02, P13-03).

Both export formats conform to `schemas/v1/{book,chunk}.schema.json` by construction:
those schemas are `Book.model_json_schema()`/`Chunk.model_json_schema()` plus `$id`,
`$schema` and `x-schema-version` metadata, which constrain the schema document itself,
not instances — so any `Book`/`Chunk` written through its own model already satisfies
them, with no separate JSON Schema validation needed here.
"""

from __future__ import annotations

from delonghi.core.artifacts import read_jsonl, write_json, write_jsonl
from delonghi.core.models import Book, Chunk
from delonghi.core.ports import Storage

BOOK_FILE = "book.json"
CHUNKS_FILE = "chunks.jsonl"


def export_json(storage: Storage, path: str, book: Book) -> None:
    """P13-02: the full document, chunks apart (`Book` already excludes them)."""
    write_json(storage, path, book)


def export_jsonl(storage: Storage, chunks_path: str, export_path: str) -> int:
    """P13-03: one chunk per line, read back from P12's own artifact and copied
    through its model (re-validated on the way, not trusted as opaque bytes)."""
    chunks = read_jsonl(storage, chunks_path, Chunk)
    write_jsonl(storage, export_path, chunks)
    return len(chunks)
