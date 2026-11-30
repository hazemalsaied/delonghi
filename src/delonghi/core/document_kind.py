"""Document kind: book or article (P3-08, P3-09, SEQ-03).

An article has fewer than `article_max_pages` pages, or has neither usable bookmarks
(P4-02) nor a page classified `toc` by P1. Isolated chapters and short documents are
treated as articles. The review of an article covers only the plan and the metadata.
"""

from __future__ import annotations

from collections.abc import Sequence

from delonghi.core.models import Bookmark, DocumentKind
from delonghi.core.steps.p1_preanalysis.step import bookmarks_usable

ARTICLE_SKIPPED_STEPS = ("P4", "P6")  # no TOC for an article (§5.2)
REVIEW_SCOPE: dict[DocumentKind, tuple[str, ...]] = {
    DocumentKind.BOOK: ("toc", "summary_plan", "metadata"),
    DocumentKind.ARTICLE: ("summary_plan", "metadata"),  # SEQ-03
}


def classify_document(
    *,
    page_count: int,
    bookmarks: Sequence[Bookmark],
    toc_pages: Sequence[int],
    article_max_pages: int,
) -> DocumentKind:
    """P3-09."""
    if page_count < article_max_pages:
        return DocumentKind.ARTICLE
    if not bookmarks_usable(bookmarks) and not toc_pages:
        return DocumentKind.ARTICLE
    return DocumentKind.BOOK


def review_scope(kind: DocumentKind | None) -> tuple[str, ...]:
    """Elements validated by the human review (SEQ-02, SEQ-03)."""
    return REVIEW_SCOPE[kind or DocumentKind.BOOK]
