"""P5 extraction: blocks, pages, `docling.json` and `pages.jsonl` (P5-01 to P5-07, P5-10).

`ExtractedBlock`/`ExtractedPage` are what the `Extractor` port returns, before cleanup
(header/footer removal, dehyphenation, NFC normalization, printed page number). They are
persisted as-is in `docling.json` (`DoclingExtraction`). `PageText` is one line of the
cleaned `pages.jsonl` flow, one object per page.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Annotated

from pydantic import Field as PydanticField
from pydantic import StringConstraints

from delonghi.core.models.base import CoreModel, PersistedModel, Slug
from delonghi.core.models.enums import NumberingSystem


class BlockType(StrEnum):
    """Block types kept by the extraction (P5-03)."""

    TITLE = "title"
    PARAGRAPH = "paragraph"
    LIST = "list"
    TABLE = "table"
    FIGURE = "figure"
    IMAGE = "image"
    CAPTION = "caption"
    FOOTNOTE = "footnote"


EngineName = Annotated[str, StringConstraints(pattern=r"^(text_layer|tesseract|vision:.+)$")]
"""Engine that produced a page's retained text (P5-10): `text_layer`, `tesseract` or
`vision:{model}` (the last one set outside this step, by the vision fallback, P5-08)."""


class BoundingBox(CoreModel):
    """A block's bounding box, as a fraction of the page width and height."""

    left: float = PydanticField(ge=0.0, le=1.0)
    top: float = PydanticField(ge=0.0, le=1.0)
    right: float = PydanticField(ge=0.0, le=1.0)
    bottom: float = PydanticField(ge=0.0, le=1.0)


class ExtractedBlock(CoreModel):
    """One block of `docling.json` (P5-03). `level` is set for `title` blocks only."""

    type: BlockType
    level: int | None = PydanticField(default=None, ge=1)
    text: str
    page: int = PydanticField(ge=1)
    bbox: BoundingBox


class ExtractedPage(CoreModel):
    """One page as returned by the `Extractor` port, before cleanup (P5-02, P5-07, P5-10)."""

    index: int = PydanticField(ge=1)
    blocks: list[ExtractedBlock] = PydanticField(default_factory=list)
    engine: EngineName
    confidence: float = PydanticField(ge=0.0, le=1.0)


class DoclingExtraction(PersistedModel):
    """`05_extract/docling.json`: every block kept by the extraction, by page (P5-03)."""

    slug: Slug
    version: int = PydanticField(ge=1)
    pages: list[ExtractedPage]


class PageText(PersistedModel):
    """One line of `05_extract/pages.jsonl`: cleaned flow text and its provenance."""

    index: int = PydanticField(ge=1)
    text: str = PydanticField(
        description="Cleaned flow text: headers/footers removed, dehyphenated, NFC (P5-04, P5-06)."
    )
    engine: EngineName
    confidence: float = PydanticField(ge=0.0, le=1.0)
    printed_page_raw: str | None = PydanticField(default=None, description="P5-05.")
    printed_page_system: NumberingSystem = NumberingSystem.NONE
    printed_page_value: int | None = None
