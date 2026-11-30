"""Document argument: a PDF path or a slug designate the same document (CLI-03)."""

from __future__ import annotations

import hashlib
from pathlib import Path

import typer

from delonghi.core.models import Book, IngestionJob
from delonghi.core.ports import StateStore


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def resolve_document(argument: str, store: StateStore) -> Book:
    """The document named by `argument`. Unknown documents are usage errors (exit 2)."""
    candidate = Path(argument)
    if candidate.suffix.lower() == ".pdf" or candidate.is_file():
        if not candidate.is_file():
            raise typer.BadParameter(f"no such file: {argument}", param_hint="DOC")
        digest = file_sha256(candidate)
        for book in store.list_books():
            if book.sha256.lower() == digest:
                return book
        raise typer.BadParameter(
            f"{argument} has not been ingested (sha256 {digest[:8]}…)", param_hint="DOC"
        )
    found = store.get_book(argument)
    if found is None:
        raise typer.BadParameter(f"unknown document: {argument}", param_hint="DOC")
    return found


def latest_job(store: StateStore, slug: str, version: int | None = None) -> IngestionJob | None:
    jobs = [j for j in store.list_jobs(slug=slug) if version is None or j.version == version]
    return max(jobs, key=lambda j: (j.version, j.created_at), default=None)
