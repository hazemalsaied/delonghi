"""P0 — `ingest`: hash, slug, source copy and diagnosis (§7 P0, NAM-01 to NAM-07, NFR-22).

- `ingest_pdf` registers a new document: size limit (NFR-22), SHA-256 and slug
  (P0-01), copy to `runs/{slug}/source.pdf` (P0-02), then the diagnosis.
- `IngestStep` (P0) recomputes the diagnosis from the stored `source.pdf`, so that the
  step can run alone (GEN-12).
- `diagnose`: pages (P0-03), bookmarks, Info and XMP (P0-04), language (P0-05),
  native / scanned / mixed (P0-07). An encrypted PDF is refused by the reader (P0-06).
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

from delonghi.core import paths
from delonghi.core.artifacts import write_json
from delonghi.core.config import PipelineConfig
from delonghi.core.container import Ports
from delonghi.core.errors import DuplicateDocumentError, PdfInvalidError, PdfTooLargeError
from delonghi.core.models import Book, Bookmark, Diagnosis, DocType, PageDiagnosis
from delonghi.core.naming import find_duplicate, make_slug, usable_xmp_title
from delonghi.core.pdf_metadata import xmp_dublin_core, xmp_title
from delonghi.core.ports import PdfDocument
from delonghi.core.steps.base import StepContext, StepResult
from delonghi.core.text.language import detect_language

STEP_ID = "P0"
DIAGNOSIS_FILE = "diagnosis.json"
MIN_ALNUM = 20  # P0-03
NATIVE_ABOVE = 0.9  # P0-07
SCANNED_BELOW = 0.1
LANGUAGE_SAMPLE = 10  # pages (P0-05)
MIB = 1024 * 1024


def classify(ratio: float) -> DocType:
    """P0-07: native above 90 % of pages with text, scanned below 10 %, mixed otherwise."""
    if ratio > NATIVE_ABOVE:
        return DocType.NATIVE
    if ratio < SCANNED_BELOW:
        return DocType.SCANNED
    return DocType.MIXED


def page_diagnosis(index: int, width: float, height: float, text: str) -> PageDiagnosis:
    alnum = sum(ch.isalnum() for ch in text)
    return PageDiagnosis(
        index=index,
        width=round(width, 2),
        height=round(height, 2),
        char_count=sum(not ch.isspace() for ch in text),
        alnum_count=alnum,
        has_text_layer=alnum >= MIN_ALNUM,
    )


def sample_pages(text_pages: list[int], size: int = LANGUAGE_SAMPLE) -> list[int]:
    """Up to `size` pages spread evenly over the pages with a text layer (P0-05)."""
    if len(text_pages) <= size:
        return list(text_pages)
    step = len(text_pages) / size
    return [text_pages[int(i * step)] for i in range(size)]


def diagnose(
    document: PdfDocument, *, slug: str, sha256: str, original_filename: str, file_size: int
) -> Diagnosis:
    if document.page_count < 1:
        raise PdfInvalidError("the PDF has no page")
    pages: list[PageDiagnosis] = []
    texts: dict[int, str] = {}
    for index in range(1, document.page_count + 1):
        info = document.page_info(index)
        texts[index] = document.page_text(index)
        pages.append(page_diagnosis(index, info.width, info.height, texts[index]))
    text_pages = [p.index for p in pages if p.has_text_layer]
    ratio = len(text_pages) / len(pages)
    sample = sample_pages(text_pages)
    packet = document.xmp()
    return Diagnosis(
        slug=slug,
        sha256=sha256,
        original_filename=original_filename,
        file_size=file_size,
        page_count=len(pages),
        pages=pages,
        text_page_ratio=round(ratio, 4),
        doc_type=classify(ratio),
        main_language=detect_language(texts[i] for i in sample),
        language_sample_pages=sample,
        bookmarks=[Bookmark(title=b.title, level=b.level, page=b.page) for b in document.outline()],
        info=document.info(),
        xmp_present=packet is not None,
        xmp_title=xmp_title(packet),
        xmp=xmp_dublin_core(packet),
    )


@dataclass(frozen=True)
class IngestOutcome:
    book: Book
    diagnosis: Diagnosis


def _apply(book: Book, diagnosis: Diagnosis) -> Book:
    language = diagnosis.main_language
    return book.model_copy(
        update={
            "page_count": diagnosis.page_count,
            "doc_type": diagnosis.doc_type,
            "main_language": language,
            "languages": [] if language == "und" else [language],
        }
    )


def ingest_pdf(
    data: bytes, *, filename: str, owner_id: str, ports: Ports, config: PipelineConfig
) -> IngestOutcome:
    """Register a new PDF and write its version-1 diagnosis (P0-01 to P0-07, NFR-22)."""
    limit = config.limits.max_upload_mb * MIB
    if len(data) > limit:
        raise PdfTooLargeError(
            f"{filename} is {len(data) / MIB:.1f} MiB, above the {config.limits.max_upload_mb} MiB limit"
        )
    document = ports.pdf_reader.open(data)
    try:
        sha256 = hashlib.sha256(data).hexdigest()
        duplicate = find_duplicate(ports.state_store, owner_id=owner_id, sha256=sha256)
        if duplicate is not None:
            raise DuplicateDocumentError(
                f"{filename} is already ingested as {duplicate.slug}", slug=duplicate.slug
            )
        title = usable_xmp_title(xmp_title(document.xmp()))
        slug = make_slug(filename=filename, sha256=sha256, xmp_title=title)
        ports.storage.write(paths.source_pdf(slug), data)
        diagnosis = diagnose(
            document, slug=slug, sha256=sha256, original_filename=filename, file_size=len(data)
        )
    finally:
        document.close()
    write_json(ports.storage, paths.step_file(slug, 1, STEP_ID, DIAGNOSIS_FILE), diagnosis)
    book = _apply(
        Book(slug=slug, sha256=sha256, original_filename=filename, owner_id=owner_id), diagnosis
    )
    ports.state_store.save_book(book)
    return IngestOutcome(book=book, diagnosis=diagnosis)


class IngestStep:
    """P0 as a pipeline step: diagnosis of the stored `source.pdf` (GEN-12)."""

    id = STEP_ID
    name = "ingest"
    depends_on: tuple[str, ...] = ()

    def run(self, ctx: StepContext) -> StepResult:
        data = ctx.storage.read(paths.source_pdf(ctx.slug))
        book = ctx.ports.state_store.get_book(ctx.slug)
        filename = book.original_filename if book else "source.pdf"
        document = ctx.ports.pdf_reader.open(data)
        try:
            diagnosis = diagnose(
                document,
                slug=ctx.slug,
                sha256=hashlib.sha256(data).hexdigest(),
                original_filename=filename,
                file_size=len(data),
            )
        finally:
            document.close()
        path = ctx.artifact(DIAGNOSIS_FILE)
        write_json(ctx.storage, path, diagnosis)
        if book is not None:
            ctx.ports.state_store.save_book(_apply(book, diagnosis))
        return StepResult(artifacts=[path])
