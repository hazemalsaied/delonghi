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
        self, data: bytes, *, mode: OcrMode, languages: Sequence[str]
    ) -> list[ExtractedPage]:
        """Runs Docling (Tesseract per `mode` and `languages`, P5-01) over the whole PDF.

        One `ExtractedPage` per page, in increasing page order (P5-02, P5-03, P5-07, P5-10).
        """
        ...
