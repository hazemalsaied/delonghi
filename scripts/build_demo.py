"""Export the demo documents as static JSON for Firebase Hosting (UI-03, NFR-03).

Usage: uv run python scripts/build_demo.py [destination]

**Why static.** The project's link goes on a CV (ADR-014): the demo must show
instantly, without an account, without a cold start and without costing anything per
visit. So the `viewer` screens read files, never the API — which is also why nothing
here calls a provider or a model.

**What is exported.** The catalogue of visible documents, each document's `Book`, and
exactly the artefacts the reader loads (`web/src/api/artifactFiles.ts`): P5's pages,
P12's chunks, P1's pre-analysis with its page thumbnails, the source PDF and the cover.
Nothing else — the usage ledger, the resolved configuration and the summaries of a
document are not the reader's business, and publishing them would hand out more than
the screens ask for.

**What is never exported.** The rule is `core.visibility.is_public_demo`, the same
function `GET /public/books` applies (NFR-30): `is_demo` **and** a rights level of
`public_domain` or `licensed`. `is_demo` alone would not do — an administrator may mark
a copyrighted document as a demo, and then its full text and its chunks would be
published to anonymous visitors, which NFR-31 forbids. Sharing the function rather than
copying the rule is the point: a demo that published what the API hides would be a leak
nobody would notice until it was indexed.

A document whose artefacts are missing is exported with those it has: a demo being
ingested must not break the publication of the others.

Offline by design: a state store, a storage, and files written to disk.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from delonghi.core import paths
from delonghi.core.artifacts import read_model
from delonghi.core.errors import ArtifactNotFoundError
from delonghi.core.models import Book
from delonghi.core.models.preanalysis import PreanalysisResult
from delonghi.core.ports import StateStore, Storage
from delonghi.core.visibility import is_public_demo

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DESTINATION = REPO_ROOT / "web" / "public" / "demo"

CATALOG = "catalog.json"
BOOKS_DIR = "books"
FILES_DIR = "files"
"""The artefacts keep their logical path under `files/`, so the published URL is the
prefix plus that path: `urlFor` and `versionFile` of the front work unchanged, and the
version stays in the address as `artifactFiles.ts` requires."""


def reader_artifacts(storage: Storage, book: Book) -> list[str]:
    """The logical paths of the artefacts the reader loads, for this document.

    Read from the `Book` where it carries them (`chunks_uri`, the cover) rather than
    rebuilt, so a document whose chunks were written elsewhere is still published whole.
    The page thumbnails are listed by the pre-analysis itself, which is the only place
    that knows how many pages were rendered.
    """
    version = book.current_version
    wanted = [
        paths.source_pdf(book.slug),
        paths.step_file(book.slug, version, "P1", "pages.json"),
        paths.step_file(book.slug, version, "P5", "pages.jsonl"),
        book.chunks_uri or paths.step_file(book.slug, version, "P12", "chunks.jsonl"),
    ]
    if book.cover is not None:
        wanted.append(book.cover.uri)
        if book.cover.thumb_uri:
            wanted.append(book.cover.thumb_uri)
    wanted.extend(_page_thumbnails(storage, book, version))
    # Sorted and deduplicated: two runs on the same state must write the same bytes, and
    # a cover that is also a page thumbnail must not be copied twice.
    return sorted({path for path in wanted if _exists(storage, path)})


def _page_thumbnails(storage: Storage, book: Book, version: int) -> list[str]:
    """The page thumbnails the cover gallery shows (P1-07), from the pre-analysis."""
    try:
        preanalysis = read_model(
            storage, paths.step_file(book.slug, version, "P1", "pages.json"), PreanalysisResult
        )
    except ArtifactNotFoundError:
        return []
    return [page.thumbnail for page in preanalysis.pages if page.thumbnail]


def _exists(storage: Storage, path: str) -> bool:
    try:
        storage.read(path)
    except ArtifactNotFoundError:
        return False
    return True


def _write_json(path: Path, payload: object) -> None:
    # Same serialisation as the other exports: stable from one run to the next, so a diff
    # only ever shows a real change of the published data.
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True)
    path.write_text(f"{text}\n", encoding="utf-8")


def build_demo(state_store: StateStore, storage: Storage, destination: Path) -> list[str]:
    """Write the static demo into `destination`; returns the exported slugs, sorted."""
    books = sorted(
        (book for book in state_store.list_books() if is_public_demo(book)),
        key=lambda book: book.slug,
    )
    destination.mkdir(parents=True, exist_ok=True)
    # An empty catalogue is written on purpose: with no demo document yet (OPEN-03), the
    # front must read an empty list rather than a missing file, which it cannot tell from
    # a broken deployment.
    _write_json(destination / CATALOG, [json.loads(book.model_dump_json()) for book in books])
    for book in books:
        _write_json(
            destination / BOOKS_DIR / f"{book.slug}.json", json.loads(book.model_dump_json())
        )
        for logical in reader_artifacts(storage, book):
            target = destination / FILES_DIR / logical
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(storage.read(logical))
    return [book.slug for book in books]


def main() -> None:
    from delonghi.adapters.registry import local_runtime

    destination = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_DESTINATION
    runtime = local_runtime()
    exported = build_demo(runtime.ports.state_store, runtime.ports.storage, destination)
    print(f"wrote {len(exported)} demo document(s) to {destination}")
    for slug in exported:
        print(f"  {slug}")


if __name__ == "__main__":
    main()
