"""`Pypdfium2Reader`: the `PdfReader` port on pypdfium2 (ARCH-33, ADR-024, ADR-025).

Used locally and in the cloud image. The XMP packet is taken from the catalog's
`/Metadata` stream (pypdfium2 does not expose it). Images are encoded with Pillow.
"""

from __future__ import annotations

from io import BytesIO
from typing import Literal

import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_c

from delonghi.core.errors import PdfEncryptedError, PdfInvalidError
from delonghi.core.pdf_metadata import find_xmp_packet
from delonghi.core.ports import PdfOutlineItem, PdfPageInfo

POINTS_PER_INCH = 72
WEBP_QUALITY = 80


class Pypdfium2Document:
    def __init__(self, data: bytes, document: pdfium.PdfDocument) -> None:
        self._data = data  # pdfium reads from this buffer
        self._document = document

    @property
    def page_count(self) -> int:
        return len(self._document)

    def page_info(self, index: int) -> PdfPageInfo:
        width, height = self._document[index - 1].get_size()
        return PdfPageInfo(index=index, width=width, height=height)

    def page_text(self, index: int) -> str:
        textpage = self._document[index - 1].get_textpage()
        try:
            return str(textpage.get_text_bounded())
        finally:
            textpage.close()

    def render(
        self,
        index: int,
        *,
        dpi: int | None = None,
        width: int | None = None,
        image_format: Literal["png", "webp"] = "png",
    ) -> bytes:
        page = self._document[index - 1]
        if width is not None:
            scale = width / page.get_width()
        elif dpi is not None:
            scale = dpi / POINTS_PER_INCH
        else:
            raise ValueError("render needs a dpi or a width")
        bitmap = page.render(scale=scale, rev_byteorder=True)
        try:
            image = bitmap.to_pil()
        finally:
            bitmap.close()
        if width is not None and image.width != width:  # rounding of the scaled size
            image = image.resize((width, round(image.height * width / image.width)))
        buffer = BytesIO()
        if image_format == "webp":
            image.save(buffer, format="WEBP", quality=WEBP_QUALITY, method=4)
        else:
            image.save(buffer, format="PNG", optimize=False)
        return buffer.getvalue()

    def image_coverage(self, index: int) -> float:
        page = self._document[index - 1]
        box_left, box_bottom, box_right, box_top = page.get_bbox()  # crop box, any origin
        area = (box_right - box_left) * (box_top - box_bottom)
        if area <= 0:
            return 0.0
        largest = 0.0
        for item in page.get_objects(filter=(pdfium_c.FPDF_PAGEOBJ_IMAGE,)):
            left, bottom, right, top = item.get_pos()
            covered_w = max(0.0, min(right, box_right) - max(left, box_left))
            covered_h = max(0.0, min(top, box_top) - max(bottom, box_bottom))
            largest = max(largest, covered_w * covered_h / area)
        return round(min(largest, 1.0), 4)

    def outline(self) -> list[PdfOutlineItem]:
        return [
            PdfOutlineItem(
                title=str(item.title),
                level=item.level + 1,
                page=None if item.page_index is None else item.page_index + 1,
            )
            for item in self._document.get_toc()
        ]

    def info(self) -> dict[str, str]:
        return {k: str(v) for k, v in self._document.get_metadata_dict().items() if v}

    def xmp(self) -> str | None:
        return find_xmp_packet(self._data)

    def close(self) -> None:
        self._document.close()


class Pypdfium2Reader:
    def open(self, data: bytes) -> Pypdfium2Document:
        try:
            document = pdfium.PdfDocument(data)
        except pdfium.PdfiumError as exc:
            if "password" in str(exc).lower():
                raise PdfEncryptedError("the PDF is encrypted and needs a password") from exc
            raise PdfInvalidError(f"cannot read the PDF: {exc}") from exc
        if len(document) == 0:
            document.close()
            raise PdfInvalidError("the PDF has no page")
        return Pypdfium2Document(data, document)
