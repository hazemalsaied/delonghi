"""Cover rectifications (P2-04, P2-05, P2-07).

Another page, a crop, an uploaded image or a cover found by ISBN (OpenLibrary Covers
through `MetadataSource`). The result is recorded with provenance `manual` and the
operation applied. It works on one document at a time, whether it came from a one-shot
job or a batch (P2-07).
"""

from __future__ import annotations

from delonghi.core import paths
from delonghi.core.container import Ports
from delonghi.core.errors import (
    CoverNotFoundError,
    DocumentNotFoundError,
    InvalidRectificationError,
)
from delonghi.core.isbn import as_isbn
from delonghi.core.models import Book, Cover, CoverOperation, CoverRectification, Provenance
from delonghi.core.steps.p2_cover import render_dpi, render_page, write_cover

MAX_CROP_DPI = 600


def _book(ports: Ports, slug: str) -> Book:
    book = ports.state_store.get_book(slug)
    if book is None:
        raise DocumentNotFoundError(f"unknown document {slug}")
    return book


def _render(ports: Ports, slug: str, page: int, *, zoom: float = 1.0) -> bytes:
    """Page rendering for the cover; `zoom` > 1 renders finer before a crop (P2-04)."""
    document = ports.pdf_reader.open(ports.storage.read(paths.source_pdf(slug)))
    try:
        if not 1 <= page <= document.page_count:
            raise InvalidRectificationError(
                f"page {page} does not exist ({document.page_count} pages)"
            )
        if zoom > 1:
            base = render_dpi(document, page)
            return document.render(page, dpi=min(MAX_CROP_DPI, round(base * zoom)))
        return render_page(document, page)
    finally:
        document.close()


def _by_isbn(ports: Ports, isbn: str) -> bytes:
    digits = as_isbn(isbn)
    if digits is None:
        raise InvalidRectificationError(f"not an ISBN-10 or ISBN-13: {isbn!r}")
    for source in ports.metadata_sources:
        image = source.cover_image(digits)
        if image:
            return image
    raise CoverNotFoundError(f"no cover found for ISBN {isbn}")


def rectify(slug: str, rectification: CoverRectification, *, ports: Ports) -> Cover:
    """Apply a manual rectification and save it on the document (P2-04, P2-05)."""
    book = _book(ports, slug)
    current = book.cover.source_page if book.cover else None
    page: int | None = None
    match rectification.operation:
        case CoverOperation.SELECT_PAGE:
            if rectification.page is None:
                raise InvalidRectificationError("select_page needs a page")
            page = rectification.page
            image = _render(ports, slug, page)
        case CoverOperation.CROP:
            box = rectification.crop
            if box is None:
                raise InvalidRectificationError("crop needs a crop box")
            if not (box.left < box.right and box.top < box.bottom):
                raise InvalidRectificationError("crop box is empty or inverted")
            page = rectification.page or current or 1
            zoom = 1 / min(box.right - box.left, box.bottom - box.top)
            image = ports.image_processor.crop(
                _render(ports, slug, page, zoom=zoom),
                left=box.left,
                top=box.top,
                right=box.right,
                bottom=box.bottom,
            )
        case CoverOperation.UPLOAD:
            if not rectification.upload_uri:
                raise InvalidRectificationError("upload needs an uploaded image")
            # The document's own files, or an upload (`uploads/{user_id}/`, NAM-10).
            # Which user may use which upload is decided where the caller is known — the
            # API route, which read the owner from the token before storing this request
            # on the step. Here there is no caller: the worker runs what was approved.
            if not rectification.upload_uri.startswith(
                (paths.document_dir(slug), f"{paths.UPLOAD_ROOT}/")
            ):
                raise InvalidRectificationError("the uploaded image must belong to this document")
            image = ports.storage.read(rectification.upload_uri)
        case CoverOperation.ISBN:
            if not rectification.isbn:
                raise InvalidRectificationError("isbn needs an ISBN")
            image = _by_isbn(ports, rectification.isbn)
    large, thumb = write_cover(image, ports=ports, slug=slug, version=book.current_version)
    cover = Cover(
        uri=large,
        thumb_uri=thumb,
        source_page=page,
        source=Provenance.MANUAL,
        rectification=rectification,
    )
    ports.state_store.save_book(book.model_copy(update={"cover": cover}))
    return cover
