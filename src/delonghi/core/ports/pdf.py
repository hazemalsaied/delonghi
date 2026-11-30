"""`PdfReader` port: reading and rendering PDFs outside the core (ARCH-33, ADR-024)."""

from __future__ import annotations

from typing import Literal, Protocol, runtime_checkable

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

    def render(
        self,
        index: int,
        *,
        dpi: int | None = None,
        width: int | None = None,
        image_format: Literal["png", "webp"] = "png",
    ) -> bytes:
        """Image of the page, at `dpi` or scaled to `width` pixels (P1-05, P1-07, P4-05)."""
        ...

    def image_coverage(self, index: int) -> float:
        """Share of the page area covered by its largest image (0 to 1, P1-04)."""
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
