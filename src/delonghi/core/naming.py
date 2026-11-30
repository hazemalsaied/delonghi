"""Document slug (SPEC §6.1, NAM-01 to NAM-07, ADR-012).

The slug is computed once, at P0. No function here recomputes it for an existing
document: a corrected title never changes the slug (NAM-05).
"""

from __future__ import annotations

import re

from anyascii import anyascii

from delonghi.core.models import Book
from delonghi.core.ports import StateStore

BASE_MAX_LENGTH = 60
EMPTY_BASE = "document"

_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_NON_ALNUM = re.compile(r"[^a-z0-9]+")
_PDF_EXTENSION = re.compile(r"\.pdf$", re.I)

# XMP titles that say nothing about the document (NAM-02).
_PLACEHOLDER_TITLES = {"untitled", "sans titre", "document", "titre", "title", "no title"}
_FILE_LIKE_TITLE = re.compile(
    r"(^microsoft (word|powerpoint|excel)\b)|(\.(pdf|docx?|odt|rtf|txt|indd|tex|ps)$)", re.I
)


def make_base(text: str) -> str:
    """NAM-03 transformation. May return an empty string (see NAM-04)."""
    base = _NON_ALNUM.sub("-", anyascii(text).lower()).strip("-")
    if len(base) <= BASE_MAX_LENGTH:
        return base
    cut = base[:BASE_MAX_LENGTH]
    if base[BASE_MAX_LENGTH] != "-" and "-" in cut:
        cut = cut[: cut.rindex("-")]
    return cut.strip("-")


def usable_xmp_title(title: str | None) -> str | None:
    """The XMP title if it can name the document, else `None` (NAM-02)."""
    if title is None:
        return None
    stripped = title.strip()
    if (
        not make_base(stripped)
        or stripped.lower() in _PLACEHOLDER_TITLES
        or _FILE_LIKE_TITLE.search(stripped)
    ):
        return None
    return stripped


def _filename_stem(filename: str) -> str:
    name = filename.replace("\\", "/").rsplit("/", 1)[-1]
    return _PDF_EXTENSION.sub("", name)


def make_slug(*, filename: str, sha256: str, xmp_title: str | None = None) -> str:
    """`{base}-{h8}` (NAM-01): base from the usable XMP title, else from the file name."""
    digest = sha256.lower()
    if not _SHA256.match(digest):
        raise ValueError(f"not a SHA-256 hex digest: {sha256!r}")
    source = usable_xmp_title(xmp_title) or _filename_stem(filename)
    base = make_base(source) or EMPTY_BASE
    return f"{base}-{digest[:8]}"


def find_duplicate(store: StateStore, *, owner_id: str, sha256: str) -> Book | None:
    """An existing document of the same user with the same file hash (NAM-07)."""
    digest = sha256.lower()
    for book in store.list_books(owner_id=owner_id):
        if book.sha256.lower() == digest:
            return book
    return None
