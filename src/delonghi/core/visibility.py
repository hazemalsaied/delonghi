"""Who may read a document (NFR-30, NFR-31).

One rule, in one place. It was written twice — in `api/routes/public.py` and in
`api/routes/books.py` — and the static demo export (UI-03) would have been a third:
three copies of a rule about what an anonymous visitor may read is three chances to
disagree, and the one that drifts is the one that leaks.

NFR-30 is the rule itself: only a document marked `is_demo` whose rights level is
`public_domain` or `licensed` is readable by a `viewer`. NFR-31 follows from it — the
full text and the chunks of a `copyrighted` document stay with its owner and the
`admin` — and that is why `is_demo` alone is not enough: an administrator may well mark
a copyrighted document as a demo, and the rights level is what decides.
"""

from __future__ import annotations

from delonghi.core.models import Book
from delonghi.core.models.enums import RightsLevel

__all__ = ["PUBLIC_DEMO_RIGHTS", "is_public_demo"]

PUBLIC_DEMO_RIGHTS = frozenset({RightsLevel.PUBLIC_DOMAIN, RightsLevel.LICENSED})
"""The rights levels a `viewer` may read (NFR-30)."""


def is_public_demo(book: Book) -> bool:
    """`True` if `book` is readable without an account (NFR-30)."""
    return book.is_demo and book.rights_level in PUBLIC_DEMO_RIGHTS
