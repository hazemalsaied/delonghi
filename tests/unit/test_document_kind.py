"""Tests du type de document, livre ou article (P3-08, P3-09, SEQ-03)."""

from __future__ import annotations

import pytest

from delonghi.core.document_kind import classify_document, review_scope
from delonghi.core.models import Bookmark, DocumentKind

BOOKMARKS = [
    Bookmark(title=f"Ch. {i}", level=1, page=p) for i, p in enumerate([3, 10, 20], start=1)
]


@pytest.mark.parametrize(
    ("page_count", "toc_pages", "expected"),
    [(24, [5], DocumentKind.ARTICLE), (25, [5], DocumentKind.BOOK), (300, [5], DocumentKind.BOOK)],
)
def test_page_threshold(page_count: int, toc_pages: list[int], expected: DocumentKind) -> None:
    """Vérifie P3-09 : moins de `article_max_pages` (25) pages → `article` ; 25 pages avec TDM → `book`."""
    assert (
        classify_document(
            page_count=page_count, bookmarks=[], toc_pages=toc_pages, article_max_pages=25
        )
        is expected
    )


def test_no_bookmarks_nor_toc_is_an_article_whatever_the_length() -> None:
    """Vérifie P3-09 : sans signets exploitables ni page `toc`, le document est un article, quel que soit son nombre de pages."""
    assert (
        classify_document(page_count=400, bookmarks=[], toc_pages=[], article_max_pages=25)
        is DocumentKind.ARTICLE
    )


def test_usable_bookmarks_make_a_book() -> None:
    """Vérifie P3-09, P4-02 : des signets exploitables suffisent à faire un livre."""
    assert (
        classify_document(page_count=80, bookmarks=BOOKMARKS, toc_pages=[], article_max_pages=25)
        is DocumentKind.BOOK
    )


def test_threshold_is_configurable() -> None:
    """Vérifie P3-09 : le seuil `article_max_pages` est celui de la configuration."""
    assert (
        classify_document(page_count=40, bookmarks=BOOKMARKS, toc_pages=[2], article_max_pages=50)
        is DocumentKind.ARTICLE
    )


def test_article_review_covers_plan_and_metadata_only() -> None:
    """Vérifie SEQ-03 : pour un article, la revue porte sur le plan et les métadonnées ; pour un livre, aussi sur la TDM."""
    assert review_scope(DocumentKind.ARTICLE) == ("summary_plan", "metadata")
    assert review_scope(DocumentKind.BOOK) == ("toc", "summary_plan", "metadata")
    assert review_scope(None) == review_scope(DocumentKind.BOOK)
