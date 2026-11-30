"""P2 — `cover`: cover page and its two WebP renderings (P2-01 to P2-03).

The first page classified `cover` by P1 is rendered, or page 1 (P2-01); two WebP files
are written, 1200 px and 300 px high (P2-02). No double-page or shifted-cover detection
is attempted (P2-03). A cover rectified by hand is never overwritten (GEN-15).
"""

from __future__ import annotations

import math

from delonghi.core import paths
from delonghi.core.artifacts import read_model
from delonghi.core.container import Ports
from delonghi.core.models import Cover, Provenance, StepStatus
from delonghi.core.models.preanalysis import PageClass, PreanalysisResult
from delonghi.core.ports import PdfDocument
from delonghi.core.steps.base import StepContext, StepResult

STEP_ID = "P2"
COVER_FILE = "cover.webp"
THUMB_FILE = "cover_thumb.webp"
LARGE_HEIGHT = 1200
THUMB_HEIGHT = 300
POINTS_PER_INCH = 72


def select_cover_page(pages: PreanalysisResult) -> int:
    """First page classified `cover`, otherwise page 1 (P2-01)."""
    covers = pages.pages_with(PageClass.COVER)
    return min(covers) if covers else 1


def render_dpi(document: PdfDocument, index: int) -> int:
    """Resolution giving at least 1200 px of page height (P2-02)."""
    height = document.page_info(index).height or 842.0
    return max(POINTS_PER_INCH, math.ceil(LARGE_HEIGHT * POINTS_PER_INCH / height))


def render_page(document: PdfDocument, index: int) -> bytes:
    """PNG of the page, fine enough for the 1200 px rendering (P2-02)."""
    return document.render(index, dpi=render_dpi(document, index))


def write_cover(image: bytes, *, ports: Ports, slug: str, version: int) -> tuple[str, str]:
    """Write `02_cover/cover.webp` and `02_cover/cover_thumb.webp` from any image."""
    large = paths.step_file(slug, version, STEP_ID, COVER_FILE)
    thumb = paths.step_file(slug, version, STEP_ID, THUMB_FILE)
    ports.storage.write(large, ports.image_processor.to_webp(image, height=LARGE_HEIGHT))
    ports.storage.write(thumb, ports.image_processor.to_webp(image, height=THUMB_HEIGHT))
    return large, thumb


class CoverStep:
    id = STEP_ID
    name = "cover"
    depends_on: tuple[str, ...] = ("P1",)

    def run(self, ctx: StepContext) -> StepResult:
        book = ctx.ports.state_store.get_book(ctx.slug)
        if book is not None and book.cover is not None and book.cover.source is Provenance.MANUAL:
            return self._keep_manual(ctx, book.cover)
        pages = read_model(ctx.storage, ctx.artifact_of("P1", "pages.json"), PreanalysisResult)
        index = select_cover_page(pages)
        document = ctx.ports.pdf_reader.open(ctx.storage.read(paths.source_pdf(ctx.slug)))
        try:
            image = render_page(document, index)
        finally:
            document.close()
        large, thumb = write_cover(image, ports=ctx.ports, slug=ctx.slug, version=ctx.version)
        if book is not None:
            cover = Cover(
                uri=large, thumb_uri=thumb, source_page=index, source=Provenance.EXTRACTED
            )
            ctx.ports.state_store.save_book(book.model_copy(update={"cover": cover}))
        return StepResult(artifacts=[large, thumb])

    @staticmethod
    def _keep_manual(ctx: StepContext, cover: Cover) -> StepResult:
        """GEN-15: keep the hand-rectified cover; copy it into a new version (NAM-12)."""
        large = ctx.artifact(COVER_FILE)
        thumb = ctx.artifact(THUMB_FILE)
        if cover.uri == large:
            return StepResult(status=StepStatus.SKIPPED, message="cover rectified by hand: kept")
        ctx.storage.write(large, ctx.storage.read(cover.uri))
        ctx.storage.write(thumb, ctx.storage.read(cover.thumb_uri))
        book = ctx.ports.state_store.get_book(ctx.slug)
        if book is not None:
            moved = cover.model_copy(update={"uri": large, "thumb_uri": thumb})
            ctx.ports.state_store.save_book(book.model_copy(update={"cover": moved}))
        return StepResult(artifacts=[large, thumb], message="cover rectified by hand: copied")
