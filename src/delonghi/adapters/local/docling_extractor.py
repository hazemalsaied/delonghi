"""`DoclingExtractor`: the `Extractor` port on Docling, Tesseract as its OCR engine
(P5-01, P5-02, P5-03, P5-07, P5-10, ADR-005).

Docling calls the `tesseract` binary itself through `TesseractCliOcrOptions` (no C
binding, consistent with ADR-025). Table structuring, picture classification, code and
formula enrichment are disabled: tables, images and figures are out of scope for this
step (T-025 completes them). Models are downloaded from Hugging Face Hub on first use
unless pre-fetched (P5-12, `scripts/preload_docling_models.py`).
"""

from __future__ import annotations

import io
import math
from collections.abc import Sequence
from typing import TYPE_CHECKING

from delonghi.core.models.extraction import BlockType, BoundingBox, ExtractedBlock, ExtractedPage
from delonghi.core.ports.extractor import OcrMode

if TYPE_CHECKING:
    from docling.datamodel.document import ConversionResult
    from docling.datamodel.pipeline_options import PdfPipelineOptions
    from docling_core.types.doc.document import DoclingDocument

# Docling `DocItemLabel` -> our reduced `BlockType` (P5-03). Tables, pictures and
# footnotes are kept as plain blocks here; their rich structure is T-025's job.
_LABEL_TO_TYPE: dict[str, BlockType] = {
    "title": BlockType.TITLE,
    "section_header": BlockType.TITLE,
    "text": BlockType.PARAGRAPH,
    "paragraph": BlockType.PARAGRAPH,
    "list_item": BlockType.LIST,
    "table": BlockType.TABLE,
    "picture": BlockType.IMAGE,
    "chart": BlockType.IMAGE,
    "caption": BlockType.CAPTION,
    "footnote": BlockType.FOOTNOTE,
    # Running headers and footers: kept as plain text so P5-04 can remove them from
    # the flow by position and repetition, not by trusting this label alone.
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
        do_table_structure=False,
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


def _blocks_by_page(document: DoclingDocument) -> dict[int, list[ExtractedBlock]]:
    blocks: dict[int, list[ExtractedBlock]] = {page_no: [] for page_no in document.pages}
    for item in document.texts:
        if not item.prov:
            continue
        prov = item.prov[0]
        page = document.pages[prov.page_no]
        box = prov.bbox.to_top_left_origin(page.size.height).normalized(page.size)
        block_type = _LABEL_TO_TYPE.get(item.label.value, BlockType.PARAGRAPH)
        level = getattr(item, "level", None)
        if block_type is BlockType.TITLE and level is None:
            level = 1
        blocks.setdefault(prov.page_no, []).append(
            ExtractedBlock(
                type=block_type,
                level=level,
                text=item.text,
                page=prov.page_no,
                bbox=BoundingBox(left=box.l, top=box.t, right=box.r, bottom=box.b),
            )
        )
    return blocks


class DoclingExtractor:
    """`Extractor` port implementation: Docling with Tesseract (P5-01, ADR-005)."""

    def extract(
        self, data: bytes, *, mode: OcrMode, languages: Sequence[str]
    ) -> list[ExtractedPage]:
        from docling.datamodel.base_models import DocumentStream, InputFormat
        from docling.document_converter import DocumentConverter, PdfFormatOption

        options = _pipeline_options(mode, languages)
        converter = DocumentConverter(
            format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=options)}
        )
        stream = DocumentStream(name="source.pdf", stream=io.BytesIO(data))
        result = converter.convert(stream)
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
