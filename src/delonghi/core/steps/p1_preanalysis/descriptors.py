"""Page descriptors and thumbnails of P1 (P1-04, P1-05, P1-07, P1-08).

A descriptor summarizes a page for the classification by the `light` model (P1-06):
truncated text, word count, full-page image, share of lines ending with a page
number, detected keywords. A page without text layer is read by a 150 dpi OCR; below
the configured confidence, it must be classified by the `VisionProvider` (P1-05).
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Literal

from pydantic import Field as PydanticField

from delonghi.core import paths
from delonghi.core.config import PipelineConfig
from delonghi.core.models import NumberingSystem
from delonghi.core.models.base import CoreModel
from delonghi.core.ports import OcrEngine, PdfDocument, Storage
from delonghi.core.text.normalize import normalize
from delonghi.core.text.numerals import parse_page_number

STEP_ID = "P1"
TEXT_LIMIT = 800  # P1-04
OCR_DPI = 150  # P1-05
THUMBNAIL_WIDTH = 300  # P1-07
FULL_PAGE_IMAGE = 0.85  # share of the page covered by one image
KEYWORDS: tuple[str, ...] = (  # P1-08 (minimum list)
    "isbn",
    "table des matières",
    "sommaire",
    "contents",
    "table of contents",
    "الفهرس",
    "المحتويات",
    "فهرس المحتويات",
    "©",
    "dépôt légal",
)
_TRAILING = " \t.…·_-–—:;,"


class PageDescriptor(CoreModel):
    index: int = PydanticField(ge=1)
    source: Literal["text_layer", "ocr"]
    text: str = PydanticField(description=f"First {TEXT_LIMIT} characters (original text).")
    word_count: int = PydanticField(ge=0)
    full_page_image: bool
    numbered_line_ratio: float = PydanticField(ge=0.0, le=1.0)
    keywords: list[str] = PydanticField(default_factory=list)
    ocr_confidence: float | None = PydanticField(default=None, ge=0.0, le=1.0)
    needs_vision: bool = False


_ARABIC_PREFIX = "[وبل]?"  # conjunction or preposition glued to the word


def _pattern(keyword: str) -> re.Pattern[str]:
    key = normalize(keyword)
    if key == "©":
        return re.compile("©")
    if key == "isbn":  # often glued to the number: ISBN978…
        return re.compile(r"(?<!\w)isbn(?![a-z])")
    if re.match(r"[\u0600-\u06ff]", key):
        return re.compile(rf"(?<!\w){_ARABIC_PREFIX}{re.escape(key)}(?!\w)")
    return re.compile(rf"(?<!\w){re.escape(key)}(?!\w)")


_PATTERNS = [(keyword, _pattern(keyword)) for keyword in KEYWORDS]


def detect_keywords(text: str) -> list[str]:
    """P1-08 keywords found in `text`, compared after normalization (NFR-ML-02)."""
    key = normalize(text)
    return [keyword for keyword, pattern in _PATTERNS if pattern.search(key)]


def numbered_line_ratio(text: str) -> float:
    """Share of non-empty lines ending with a page number, any numeral system (P6-03)."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if not lines:
        return 0.0
    numbered = sum(_ends_with_page_number(line) for line in lines)
    return round(numbered / len(lines), 4)


_LEADER = re.compile(r"(\.{2,}|…|·{2,}|_{2,}|\t| {3,})\s*\S+\s*$")


def _ends_with_page_number(line: str) -> bool:
    """Digits count anywhere at the end; a roman numeral only after leaders (dots, tab, spaces),
    so that words such as `dix`, `mi` or the pronoun `I` are not taken for page numbers."""
    tokens = line.rstrip(_TRAILING).split()
    if not tokens:
        return False
    value, system = parse_page_number(tokens[-1].strip(_TRAILING))
    if value is None:
        return False
    return system is not NumberingSystem.ROMAN or _LEADER.search(line.rstrip(" .;,:")) is not None


def describe_page(
    document: PdfDocument,
    index: int,
    *,
    has_text_layer: bool,
    ocr: OcrEngine,
    config: PipelineConfig,
) -> PageDescriptor:
    """Descriptor of one page; OCR at 150 dpi when it has no text layer (P1-04, P1-05)."""
    confidence: float | None = None
    if has_text_layer:
        text = document.page_text(index)
        source: Literal["text_layer", "ocr"] = "text_layer"
    else:
        result = ocr.recognize(
            document.render(index, dpi=OCR_DPI), languages=list(config.languages)
        )
        text, confidence, source = result.text, result.confidence, "ocr"
    threshold = config.steps.preanalysis.lowres_ocr_min_confidence
    return PageDescriptor(
        index=index,
        source=source,
        text=text[:TEXT_LIMIT],
        word_count=len(text.split()),
        full_page_image=document.image_coverage(index) >= FULL_PAGE_IMAGE,
        numbered_line_ratio=numbered_line_ratio(text),
        keywords=detect_keywords(text),
        ocr_confidence=confidence,
        needs_vision=confidence is not None and confidence < threshold,
    )


def write_thumbnails(
    document: PdfDocument, indices: Sequence[int], *, storage: Storage, slug: str, version: int
) -> list[str]:
    """WebP thumbnails, 300 px wide, of the analyzed pages (P1-07)."""
    written = []
    for index in indices:
        path = paths.step_file(slug, version, STEP_ID, f"thumbs/{paths.page_name(index, 'webp')}")
        storage.write(path, document.render(index, width=THUMBNAIL_WIDTH, image_format="webp"))
        written.append(path)
    return written
