"""`Extractor` port: structured content extraction via Docling and Tesseract
(P5-01 to P5-03, P5-07, P5-10, ADR-005).
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Literal, Protocol, runtime_checkable

from delonghi.core.models.extraction import ExtractedPage

OcrMode = Literal["auto", "force", "off"]
"""OCR mode, configurable via `steps.extract.ocr.mode` (P5-02):
`auto` OCRs only the zones without a text layer, `force` OCRs every page,
`off` never calls the OCR engine."""


@runtime_checkable
class Extractor(Protocol):
    def extract(
        self,
        data: bytes,
        *,
        mode: OcrMode,
        languages: Sequence[str],
        page_range: tuple[int, int] | None = None,
    ) -> list[ExtractedPage]:
        """Runs Docling (Tesseract per `mode` and `languages`, P5-01) over the PDF.

        One `ExtractedPage` per page, in increasing page order (P5-02, P5-03, P5-07, P5-10).

        `page_range` is the 1-based inclusive `(first, last)` slice to extract, `None`
        meaning the whole document (ARCH-43). The pages come back with their
        **document-wide** numbering whatever the range, so merging slices is a
        concatenation: numbering each slice from 1 would make the adapter renumber down
        and the core renumber up, two transformations that cancel out and whose only
        product is off-by-one bugs at the joints (ADR-033).
        """
        ...
