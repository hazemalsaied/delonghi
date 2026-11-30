"""P1 page classification and `01_preanalysis/pages.json` (P1-03, P1-04)."""

from __future__ import annotations

from enum import StrEnum
from typing import Literal

from pydantic import Field as PydanticField

from delonghi.core.models.base import CoreModel, PersistedModel, Slug


class PageClass(StrEnum):
    """Page classes (P1-03)."""

    COVER = "cover"
    BLANK = "blank"
    TITLE = "title"
    METADATA = "metadata"
    TOC = "toc"
    FRONT_MATTER = "front_matter"
    BODY = "body"
    BACK_MATTER = "back_matter"


class PageClassification(CoreModel):
    """One class of a page, with its confidence and a short justification (P1-03)."""

    label: PageClass
    confidence: float = PydanticField(ge=0.0, le=1.0)
    justification: str = PydanticField(min_length=1)


class PageClassificationResult(CoreModel):
    """Classes of one page: output of the visual classification (P1-05)."""

    page_index: int = PydanticField(ge=1)
    classes: list[PageClassification] = PydanticField(min_length=1)


class PageClassificationBatch(CoreModel):
    """Output of the single `light` call over the descriptors (P1-06)."""

    pages: list[PageClassificationResult]


class AnalyzedPage(CoreModel):
    """A page of `pages.json`: descriptor, classes and how they were obtained."""

    index: int = PydanticField(ge=1)
    position: Literal["head", "tail"]
    source: Literal["text_layer", "ocr"]
    text: str
    word_count: int = PydanticField(ge=0)
    full_page_image: bool
    numbered_line_ratio: float = PydanticField(ge=0.0, le=1.0)
    keywords: list[str] = PydanticField(default_factory=list)
    ocr_confidence: float | None = None
    classified_by: Literal["light", "vision"]
    classes: list[PageClassification] = PydanticField(min_length=1)
    thumbnail: str


class PreanalysisResult(PersistedModel):
    """`01_preanalysis/pages.json`."""

    slug: Slug
    version: int = PydanticField(ge=1)
    page_count: int = PydanticField(ge=1)
    head_pages: int = PydanticField(ge=0, description="n analyzed first pages (P1-01).")
    tail_pages: int = PydanticField(ge=0, description="m last pages analyzed, 0 if not (P1-02).")
    pages: list[AnalyzedPage]

    def pages_with(self, label: PageClass) -> list[int]:
        return [p.index for p in self.pages if any(c.label is label for c in p.classes)]
