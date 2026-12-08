"""P5 — `extract`: Docling with Tesseract OCR behind the `Extractor` port
(P5-01 to P5-07, P5-10 to P5-17, ADR-005).

`docling.json` keeps every block exactly as extracted (P5-03), untouched. `pages.jsonl`
holds, per page, the cleaned reading-flow text — repeated headers/footers removed
(P5-04), hyphenation rejoined and normalized to NFC (P5-06) — the printed page number
if one was found (P5-05), the engine and confidence that produced the page (P5-07,
P5-10), and the page's footnotes, images, figures and tables (`elements`, P5-13).

A `caption`-type block immediately following an `image`, `figure` or `table` block on
the same page is taken as that block's legend (P5-15, P5-16): the spec does not fix
this convention, and Docling does not expose a caption/figure link beyond its own,
sometimes wrong, layout classification.

A footnote's call marker is its block's text up to the first `.` (`"1. Texte."` ->
call `"1"`, text `"Texte."`); the block holding the call is the first other block
(not a footnote) on the page whose text contains that marker and that carries an `id`
(set by the extractor) — a best-effort, documented heuristic, since the spec marks it
« quand détectable » (P5-14).

Vision fallback (P5-08, P5-09, P5-11, ADR-021) is disabled by default (`fallback:
none`): pages under `min_confidence` are left as extracted and marked
`low_confidence`. With `fallback: vision`, those pages are reprocessed by the
`VisionProvider`; `force_vision_pages`/`force_vision_all` reprocess specific pages or
the whole document regardless of `fallback`. A reprocessed page's flow text is
replaced by the vision transcription, its `engine` becomes `vision:{model}`, and it is
marked `ocr_fallback`.
"""

from __future__ import annotations

import itertools
from collections.abc import Iterator, Sequence

from delonghi.core import paths
from delonghi.core.artifacts import read_model, write_json, write_jsonl
from delonghi.core.config import ExtractConfig, OcrConfig
from delonghi.core.errors import InvalidModelOutputError
from delonghi.core.models import (
    BlockType,
    Diagnosis,
    DoclingExtraction,
    Element,
    ExtractedBlock,
    ExtractedPage,
    FootnoteElement,
    ImageElement,
    NumberingSystem,
    PageText,
    TableCell,
    TableElement,
)
from delonghi.core.ports import CallContext, PdfDocument, VisionRequest
from delonghi.core.prompts import PromptRegistry
from delonghi.core.steps.base import StepContext, StepResult
from delonghi.core.text.cleanup import clean_text, find_printed_page_number, remove_repeated_blocks

STEP_ID = "P5"
DOCLING_FILE = "docling.json"
PAGES_FILE = "pages.jsonl"
IMAGE_DPI = 200
"""Page render resolution for cropping images, figures and table captures (P5-15, P5-16)."""

VISION_PROMPT = ("p5_extract_vision", 1)
"""Vision fallback prompt (P5-08, P5-09)."""

_IMAGE_TYPES = (BlockType.IMAGE, BlockType.FIGURE)
_KEEP_KEY = {
    BlockType.FOOTNOTE: "footnotes",
    BlockType.IMAGE: "images",
    BlockType.FIGURE: "figures",
    BlockType.TABLE: "tables",
}


def _caption_after(blocks: Sequence[ExtractedBlock], index: int) -> str | None:
    following = index + 1
    if following < len(blocks) and blocks[following].type is BlockType.CAPTION:
        return blocks[following].text
    return None


def _footnote_call_and_text(block: ExtractedBlock) -> tuple[str, str]:
    call, _, rest = block.text.partition(".")
    return call.strip(), rest.strip()


def _footnote_block_id(
    call: str, blocks: Sequence[ExtractedBlock], footnote: ExtractedBlock
) -> str | None:
    for other in blocks:
        if other is footnote or other.type is BlockType.FOOTNOTE:
            continue
        if other.id is not None and call in other.text:
            return other.id
    return None


def _table_grid(rows: int, cols: int, cells: Sequence[TableCell]) -> list[list[str]]:
    grid = [["" for _ in range(cols)] for _ in range(rows)]
    for cell in cells:
        if cell.row < rows and cell.col < cols:
            grid[cell.row][cell.col] = cell.text
    return grid


def _table_markdown(rows: int, cols: int, cells: Sequence[TableCell]) -> str:
    grid = _table_grid(rows, cols, cells)
    lines = ["| " + " | ".join(row) + " |" for row in grid]
    if lines:
        lines.insert(1, "| " + " | ".join("---" for _ in range(cols)) + " |")
    return "\n".join(lines) + "\n"


def _table_html(rows: int, cols: int, cells: Sequence[TableCell]) -> str:
    by_position = {(cell.row, cell.col): cell for cell in cells}
    spanned = {
        (row, col)
        for cell in cells
        for row in range(cell.row, cell.row + cell.row_span)
        for col in range(cell.col, cell.col + cell.col_span)
        if (row, col) != (cell.row, cell.col)
    }
    rows_html = []
    for row in range(rows):
        cells_html = []
        for col in range(cols):
            if (row, col) in spanned:
                continue
            cell = by_position.get((row, col))
            if cell is None:
                cells_html.append("<td></td>")
                continue
            attrs = ""
            if cell.row_span > 1:
                attrs += f' rowspan="{cell.row_span}"'
            if cell.col_span > 1:
                attrs += f' colspan="{cell.col_span}"'
            cells_html.append(f"<td{attrs}>{cell.text}</td>")
        rows_html.append("<tr>" + "".join(cells_html) + "</tr>")
    return "<table><tbody>" + "".join(rows_html) + "</tbody></table>"


def _needs_vision(ocr: OcrConfig, page: ExtractedPage) -> bool:
    if ocr.force_vision_all or page.index in ocr.force_vision_pages:
        return True
    return ocr.fallback == "vision" and page.confidence < ocr.min_confidence


class ExtractStep:
    id = STEP_ID
    name = "extract"
    depends_on: tuple[str, ...] = ("P0",)

    def run(self, ctx: StepContext) -> StepResult:
        settings = ctx.config.steps.extract
        data = ctx.storage.read(paths.source_pdf(ctx.slug))
        # Opened before the extraction, because the slicing of ARCH-43 needs the page
        # count — and the PDF is what holds it. The same handle then serves the page
        # images and the element extraction, instead of parsing the file twice.
        document = ctx.ports.pdf_reader.open(data)
        try:
            pages = self._extract(ctx, data, settings, document.page_count)

            docling_path = ctx.artifact(DOCLING_FILE)
            write_json(
                ctx.storage,
                docling_path,
                DoclingExtraction(slug=ctx.slug, version=ctx.version, pages=pages),
            )
            artifacts = [docling_path]

            flow = remove_repeated_blocks(pages) if settings.remove_headers_footers else pages
            element_ids = itertools.count(1)
            entries = [
                self._page_text(ctx, document, original, cleaned, settings, element_ids, artifacts)
                for original, cleaned in zip(pages, flow, strict=True)
            ]
        finally:
            document.close()

        pages_path = ctx.artifact(PAGES_FILE)
        write_jsonl(ctx.storage, pages_path, entries)
        artifacts.append(pages_path)
        return StepResult(artifacts=artifacts)

    def _extract(
        self, ctx: StepContext, data: bytes, settings: ExtractConfig, page_count: int
    ) -> list[ExtractedPage]:
        """The document's pages, in one pass or slice by slice (ARCH-43).

        A long document is extracted by slices of `max_pages_per_slice` pages because a
        single pass over a thousand pages holds the whole layout analysis in memory at
        once, which is what makes the worker run out of it. Below the threshold nothing
        changes, and the port is called without a range: a short document must not pay
        for a mechanism it does not need.

        **The slices are merged in memory, then written once.** A failure on one slice
        therefore fails the step (STEP-07) and leaves no artifact at all, rather than a
        `pages.jsonl` truncated at the joint — which the next steps would read as a
        complete document silently missing its end. There is no resuming at the failing
        slice either: that would mean persisting partial state between slices, which
        STEP-03's idempotence does not provide for, so a re-run starts from the first.

        The page count comes from the PDF itself rather than from P0's diagnosis: it is
        the source of truth for it, and P5 would otherwise need that artifact on every
        run, where today it only reads it for the vision fallback.
        """
        limit = settings.max_pages_per_slice
        if page_count <= limit:
            return ctx.ports.extractor.extract(
                data, mode=settings.ocr.mode, languages=ctx.config.languages
            )
        pages: list[ExtractedPage] = []
        for first in range(1, page_count + 1, limit):
            last = min(first + limit - 1, page_count)
            pages.extend(
                ctx.ports.extractor.extract(
                    data,
                    mode=settings.ocr.mode,
                    languages=ctx.config.languages,
                    page_range=(first, last),
                )
            )
        return pages

    def _page_text(
        self,
        ctx: StepContext,
        document: PdfDocument,
        original: ExtractedPage,
        flow: ExtractedPage,
        settings: ExtractConfig,
        element_ids: Iterator[int],
        artifacts: list[str],
    ) -> PageText:
        found = find_printed_page_number(original.blocks)
        raw, system, value = found if found else (None, NumberingSystem.NONE, None)
        elements = self._elements(ctx, document, original, settings.keep, element_ids, artifacts)
        ocr = settings.ocr
        if _needs_vision(ocr, original):
            text, engine = self._vision_fallback(ctx, document, original)
            ocr_fallback, low_confidence = True, False
        else:
            text = clean_text("\n".join(block.text for block in flow.blocks))
            engine = original.engine
            ocr_fallback = False
            low_confidence = ocr.fallback == "none" and original.confidence < ocr.min_confidence
        return PageText(
            index=original.index,
            text=text,
            engine=engine,
            confidence=original.confidence,
            printed_page_raw=raw,
            printed_page_system=system,
            printed_page_value=value,
            elements=elements,
            low_confidence=low_confidence,
            ocr_fallback=ocr_fallback,
        )

    def _vision_fallback(
        self, ctx: StepContext, document: PdfDocument, page: ExtractedPage
    ) -> tuple[str, str]:
        """Reprocess one page's flow text with the `VisionProvider` (P5-08, P5-09, P5-11)."""
        diagnosis = read_model(ctx.storage, ctx.artifact_of("P0", "diagnosis.json"), Diagnosis)
        prompts = ctx.prompts or PromptRegistry.from_repository()
        rendered = prompts.get(*VISION_PROMPT).render(
            main_language=diagnosis.main_language, page_index=page.index
        )
        image = document.render(page.index, dpi=IMAGE_DPI)
        response = ctx.ports.vision.analyze(
            VisionRequest(
                context=CallContext(slug=ctx.slug, version=ctx.version, step=STEP_ID),
                prompt_name=rendered.name,
                prompt_version=rendered.version,
                prompt=f"{rendered.system}\n\n{rendered.user}".strip(),
                image=image,
                media_type="image/png",
                page_index=page.index,
            )
        )
        if not response.text.strip():
            raise InvalidModelOutputError(
                f"{rendered.name}: empty vision transcription for page {page.index}"
            )
        return clean_text(response.text), f"vision:{ctx.ports.vision.model}"

    def _elements(
        self,
        ctx: StepContext,
        document: PdfDocument,
        page: ExtractedPage,
        keep: Sequence[str],
        element_ids: Iterator[int],
        artifacts: list[str],
    ) -> list[Element]:
        blocks = page.blocks
        elements: list[Element] = []
        image_rank, table_rank = itertools.count(1), itertools.count(1)
        for index, block in enumerate(blocks):
            key = _KEEP_KEY.get(block.type)
            if key is None or key not in keep:
                continue
            if block.type is BlockType.FOOTNOTE:
                elements.append(self._footnote(block, blocks, next(element_ids)))
            elif block.type in _IMAGE_TYPES:
                caption = _caption_after(blocks, index)
                elements.append(
                    self._image(
                        ctx,
                        document,
                        block,
                        caption,
                        next(image_rank),
                        next(element_ids),
                        artifacts,
                    )
                )
            elif block.type is BlockType.TABLE:
                caption = _caption_after(blocks, index)
                elements.append(
                    self._table(
                        ctx,
                        document,
                        block,
                        caption,
                        next(table_rank),
                        next(element_ids),
                        artifacts,
                    )
                )
        return elements

    @staticmethod
    def _footnote(
        block: ExtractedBlock, blocks: Sequence[ExtractedBlock], element_id: int
    ) -> FootnoteElement:
        call, text = _footnote_call_and_text(block)
        return FootnoteElement(
            id=f"e{element_id:04d}",
            page=block.page,
            call=call,
            text=text,
            block_id=_footnote_block_id(call, blocks, block),
        )

    def _crop(self, ctx: StepContext, document: PdfDocument, block: ExtractedBlock) -> bytes:
        rendered = document.render(block.page, dpi=IMAGE_DPI)
        bbox = block.bbox
        return ctx.ports.image_processor.crop(
            rendered, left=bbox.left, top=bbox.top, right=bbox.right, bottom=bbox.bottom
        )

    def _image(
        self,
        ctx: StepContext,
        document: PdfDocument,
        block: ExtractedBlock,
        caption: str | None,
        rank: int,
        element_id: int,
        artifacts: list[str],
    ) -> ImageElement:
        png = self._crop(ctx, document, block)
        width, height = ctx.ports.image_processor.size(png)
        path = ctx.artifact(f"images/{paths.page_name(block.page, 'png', k=rank)}")
        ctx.storage.write(path, png)
        artifacts.append(path)
        return ImageElement(
            kind=block.type.value,  # type: ignore[arg-type]
            id=f"e{element_id:04d}",
            page=block.page,
            rank=rank,
            path=path,
            caption=caption,
            bbox=block.bbox,
            width=width,
            height=height,
        )

    def _table(
        self,
        ctx: StepContext,
        document: PdfDocument,
        block: ExtractedBlock,
        caption: str | None,
        rank: int,
        element_id: int,
        artifacts: list[str],
    ) -> TableElement:
        rows = block.table_rows or 0
        cols = block.table_cols or 0
        cells = block.table_cells or []
        json_path = ctx.artifact(f"tables/{paths.page_name(block.page, 'json', k=rank)}")
        markdown_path = ctx.artifact(f"tables/{paths.page_name(block.page, 'md', k=rank)}")
        html_path = ctx.artifact(f"tables/{paths.page_name(block.page, 'html', k=rank)}")
        image_path = ctx.artifact(f"tables/{paths.page_name(block.page, 'png', k=rank)}")
        table = TableElement(
            id=f"e{element_id:04d}",
            page=block.page,
            rank=rank,
            caption=caption,
            rows=rows,
            cols=cols,
            cells=list(cells),
            json_path=json_path,
            markdown_path=markdown_path,
            html_path=html_path,
            image_path=image_path,
        )
        write_json(ctx.storage, json_path, table)
        ctx.storage.write(markdown_path, _table_markdown(rows, cols, cells).encode())
        ctx.storage.write(html_path, _table_html(rows, cols, cells).encode())
        ctx.storage.write(image_path, self._crop(ctx, document, block))
        artifacts.extend([json_path, markdown_path, html_path, image_path])
        return table
