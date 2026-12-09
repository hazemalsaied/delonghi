"""`DoclingExtractor`: the `Extractor` port on Docling, Tesseract as its OCR engine
(P5-01, P5-02, P5-03, P5-07, P5-10, P5-13, P5-16, ADR-005).

Docling calls the `tesseract` binary itself through `TesseractCliOcrOptions` (no C
binding, consistent with ADR-025). Picture classification, code and formula enrichment
stay disabled: out of scope. Models are downloaded from Hugging Face Hub on first use
unless pre-fetched (P5-12, `scripts/preload_docling_models.py`).

Docling's `DocItemLabel` has no distinct "figure" value (only `picture` and the
deprecated `chart`): this adapter always emits `BlockType.IMAGE`, never `FIGURE`, so
the `figure` kind of `ImageElement` (P5-15) is currently only reachable through a
fake `Extractor` in tests, not through this real one.
"""

from __future__ import annotations

import io
import math
from collections.abc import Sequence
from typing import TYPE_CHECKING

from delonghi.core.models.extraction import (
    BlockType,
    BoundingBox,
    ExtractedBlock,
    ExtractedPage,
    TableCell,
)
from delonghi.core.ports.extractor import OcrMode

if TYPE_CHECKING:
    from docling.datamodel.document import ConversionResult
    from docling.datamodel.pipeline_options import PdfPipelineOptions
    from docling_core.types.doc.common.reference import ProvenanceItem
    from docling_core.types.doc.document import DoclingDocument
    from docling_core.types.doc.items.table.table import TableItem as DoclingTableItem

# Docling `DocItemLabel` -> our reduced `BlockType` (P5-03). Running headers and
# footers are kept as plain text so P5-04 can remove them from the flow by position
# and repetition, not by trusting this label alone.
_LABEL_TO_TYPE: dict[str, BlockType] = {
    "title": BlockType.TITLE,
    "section_header": BlockType.TITLE,
    "text": BlockType.PARAGRAPH,
    "paragraph": BlockType.PARAGRAPH,
    "list_item": BlockType.LIST,
    "caption": BlockType.CAPTION,
    "footnote": BlockType.FOOTNOTE,
    "page_header": BlockType.PARAGRAPH,
    "page_footer": BlockType.PARAGRAPH,
}


def _pipeline_options(mode: OcrMode, languages: Sequence[str]) -> PdfPipelineOptions:
    from docling.datamodel.pipeline_options import (
        OcrMode as DoclingOcrMode,
    )
    from docling.datamodel.pipeline_options import (
        PdfPipelineOptions,
        TesseractCliOcrOptions,
    )

    ocr_options = TesseractCliOcrOptions(
        lang=list(languages),
        mode=DoclingOcrMode.FULL_PAGE if mode == "force" else DoclingOcrMode.DEFAULT,
    )
    return PdfPipelineOptions(
        do_ocr=mode != "off",
        ocr_options=ocr_options,
        do_table_structure=True,
        do_picture_classification=False,
        do_code_enrichment=False,
        do_formula_enrichment=False,
    )


def _engine_and_confidence(result: ConversionResult, page_no: int) -> tuple[str, float]:
    """`text_layer` or `tesseract`, with the matching score (P5-07, P5-10).

    Docling scores `ocr_score` only on pages it actually ran OCR on; it is `nan`
    otherwise, so a real value there means Tesseract produced the retained text.
    """
    scores = result.confidence.pages[page_no]
    if scores.ocr_score is not None and not math.isnan(scores.ocr_score):
        return "tesseract", float(scores.ocr_score)
    parse_score = scores.parse_score
    return "text_layer", 0.0 if parse_score is None or math.isnan(parse_score) else float(
        parse_score
    )


def _bbox(document: DoclingDocument, prov: ProvenanceItem) -> BoundingBox:
    page = document.pages[prov.page_no]
    box = prov.bbox.to_top_left_origin(page.size.height).normalized(page.size)
    return BoundingBox(left=box.l, top=box.t, right=box.r, bottom=box.b)


def _table_cells(item: DoclingTableItem) -> list[TableCell]:
    return [
        TableCell(
            row=cell.start_row_offset_idx,
            col=cell.start_col_offset_idx,
            row_span=cell.row_span,
            col_span=cell.col_span,
            text=cell.text,
        )
        for cell in item.data.table_cells
    ]


def _block(document: DoclingDocument, item: object, prov: ProvenanceItem) -> ExtractedBlock:
    label = item.label.value  # type: ignore[attr-defined]
    if label == "table":
        table = item  # type: DoclingTableItem  # type: ignore[assignment]
        return ExtractedBlock(
            type=BlockType.TABLE,
            text=table.export_to_markdown(document),
            page=prov.page_no,
            bbox=_bbox(document, prov),
            table_rows=table.data.num_rows,
            table_cols=table.data.num_cols,
            table_cells=_table_cells(table),
        )
    if label in ("picture", "chart"):
        # A chart is layout-classified like a picture; `do_chart_extraction` is off
        # (out of scope), and either way it is not a `TextItem`, so it has no `.text`.
        return ExtractedBlock(
            type=BlockType.IMAGE, text="", page=prov.page_no, bbox=_bbox(document, prov)
        )
    block_type = _LABEL_TO_TYPE.get(label, BlockType.PARAGRAPH)
    level = getattr(item, "level", None)
    if block_type is BlockType.TITLE and level is None:
        level = 1
    return ExtractedBlock(
        type=block_type,
        level=level,
        text=item.text,  # type: ignore[attr-defined]
        page=prov.page_no,
        bbox=_bbox(document, prov),
    )


def _blocks_by_page(document: DoclingDocument) -> dict[int, list[ExtractedBlock]]:
    """Every text, table and picture item, by page, in reading order (P5-03, P5-13,
    P5-16). `iterate_items` (not the flat `document.texts`) keeps a table's cells out
    of the flow as plain paragraphs, and `FURNITURE` keeps running headers/footers in
    (needed by P5-04), both excluded from its default.
    """
    from docling_core.types.doc.common.content_layer import ContentLayer

    blocks: dict[int, list[ExtractedBlock]] = {page_no: [] for page_no in document.pages}
    layers = {ContentLayer.BODY, ContentLayer.FURNITURE}
    for item, _level in document.iterate_items(included_content_layers=layers):
        if not item.prov:  # type: ignore[attr-defined]
            continue
        prov = item.prov[0]  # type: ignore[attr-defined]
        blocks.setdefault(prov.page_no, []).append(_block(document, item, prov))
    for page_blocks in blocks.values():
        for index, block in enumerate(page_blocks):
            page_blocks[index] = block.model_copy(update={"id": f"b{block.page:04d}_{index:03d}"})
    return blocks


class DoclingExtractor:
    """`Extractor` port implementation: Docling with Tesseract (P5-01, ADR-005)."""

    def extract(
        self,
        data: bytes,
        *,
        mode: OcrMode,
        languages: Sequence[str],
        page_range: tuple[int, int] | None = None,
    ) -> list[ExtractedPage]:
        from docling.datamodel.base_models import DocumentStream, InputFormat
        from docling.document_converter import DocumentConverter, PdfFormatOption

        options = _pipeline_options(mode, languages)
        converter = DocumentConverter(
            format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=options)}
        )
        stream = DocumentStream(name="source.pdf", stream=io.BytesIO(data))
        # ARCH-43: Docling's own `page_range` keeps the document-wide page numbers, which
        # is exactly the port's contract — nothing to renumber on either side.
        result = (
            converter.convert(stream)
            if page_range is None
            else converter.convert(stream, page_range=page_range)
        )
        blocks = _blocks_by_page(result.document)
        pages = []
        for page_no in sorted(result.document.pages):
            engine, confidence = _engine_and_confidence(result, page_no)
            pages.append(
                ExtractedPage(
                    index=page_no,
                    blocks=blocks.get(page_no, []),
                    engine=engine,
                    confidence=confidence,
                )
            )
        return pages
