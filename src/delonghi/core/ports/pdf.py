"""`PdfReader` port: reading and rendering PDFs outside the core (ARCH-33, ADR-024)."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from pydantic import Field as PydanticField

from delonghi.core.models.base import CoreModel


class PdfPageInfo(CoreModel):
    index: int = PydanticField(ge=1, description="1-based PDF page index.")
    width: float = PydanticField(ge=0, description="Points (1/72 inch).")
    height: float = PydanticField(ge=0)


class PdfOutlineItem(CoreModel):
    """A bookmark: title, level (1 = top) and target page (1-based) if any (P0-04)."""

    title: str
    level: int = PydanticField(ge=1)
    page: int | None = PydanticField(default=None, ge=1)


@runtime_checkable
class PdfDocument(Protocol):
    @property
    def page_count(self) -> int: ...

    def page_info(self, index: int) -> PdfPageInfo: ...

    def page_text(self, index: int) -> str: ...

    def render(self, index: int, dpi: int) -> bytes:
        """PNG image of the page (P1 thumbnails and OCR, P4 visual TOC)."""
        ...

    def outline(self) -> list[PdfOutlineItem]: ...

    def info(self) -> dict[str, str]:
        """Info dictionary, empty values removed."""
        ...

    def xmp(self) -> str | None:
        """Raw XMP packet, if one can be found."""
        ...

    def close(self) -> None: ...


@runtime_checkable
class PdfReader(Protocol):
    def open(self, data: bytes) -> PdfDocument:
        """Raises `PdfEncryptedError` (P0-06) or `PdfInvalidError`."""
        ...
