"""ISBN detection and validation (P3-03).

ISBNs are found by regular expression (ISBN-10 and ISBN-13, with or without hyphens or
spaces, Arabic-Indic digits normalized) and kept only when their check digit is valid.
"""

from __future__ import annotations

import re

_INDIC = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
_CANDIDATE = re.compile(r"(?<![0-9Xx])(?:97[89][- ]?)?(?:[0-9][- ]?){9}[0-9Xx](?![0-9Xx])")


def compact(value: str) -> str:
    """Digits (and a final X) only."""
    return re.sub(r"[^0-9X]", "", value.translate(_INDIC).upper())


_SHAPE = re.compile(r"[0-9]{9}[0-9X]|[0-9]{13}")
"""The shape of an ISBN once compacted: ISBN-10 (possible `X` check digit) or ISBN-13."""


def as_isbn(value: str) -> str | None:
    """`value` without its separators if it has the shape of an ISBN, else `None`.

    Used by whatever accepts an ISBN typed by a person (a cover rectification, P2-04):
    an ISBN is printed with hyphens — `978-2-0812-3456-7` — and that is the form copied
    from the back of a book. Shape only, deliberately: this is what tells an ISBN from
    something that is not one at all, and it is the same test the API and `cover_ops`
    apply, so the API can never refuse what the worker would have accepted. `is_valid`
    goes further and checks the check digit; it is for P3, which decides whether an ISBN
    found in a page is real.
    """
    isbn = compact(value)
    return isbn if _SHAPE.fullmatch(isbn) else None


def is_valid_isbn10(isbn: str) -> bool:
    if not re.fullmatch(r"[0-9]{9}[0-9X]", isbn):
        return False
    total = sum((10 - i) * (10 if ch == "X" else int(ch)) for i, ch in enumerate(isbn))
    return total % 11 == 0


def is_valid_isbn13(isbn: str) -> bool:
    if not re.fullmatch(r"97[89][0-9]{10}", isbn):
        return False
    total = sum((1 if i % 2 == 0 else 3) * int(ch) for i, ch in enumerate(isbn))
    return total % 10 == 0


def is_valid(value: str) -> bool:
    isbn = compact(value)
    return is_valid_isbn10(isbn) if len(isbn) == 10 else is_valid_isbn13(isbn)


def to_isbn13(value: str) -> str:
    """ISBN-13 form of a valid ISBN (ISBN-10 gets the 978 prefix and a new check digit)."""
    isbn = compact(value)
    if len(isbn) == 13:
        return isbn
    core = "978" + isbn[:9]
    check = (10 - sum((1 if i % 2 == 0 else 3) * int(ch) for i, ch in enumerate(core)) % 10) % 10
    return core + str(check)


def find_isbns(text: str) -> list[str]:
    """Valid ISBNs found in the text, in ISBN-13 form, without duplicates (P3-03)."""
    found: list[str] = []
    for match in _CANDIDATE.finditer(text.translate(_INDIC)):
        if is_valid(match.group(0)):
            isbn = to_isbn13(match.group(0))
            if isbn not in found:
                found.append(isbn)
    return found
