"""`Pypdfium2Reader`: the `PdfReader` port on pypdfium2 (ARCH-33, ADR-024).

Used locally and in the cloud image. The XMP packet is found by scanning the file
bytes (pypdfium2 does not expose it). Pages are rendered to PNG without Pillow.
"""

from __future__ import annotations

import struct
import zlib

import pypdfium2 as pdfium

from delonghi.core.errors import PdfEncryptedError, PdfInvalidError
from delonghi.core.pdf_metadata import find_xmp_packet
from delonghi.core.ports import PdfOutlineItem, PdfPageInfo


def encode_png(pixels: bytes, width: int, height: int, stride: int, channels: int) -> bytes:
    """PNG (8-bit gray or RGB/RGBA) from raw rows, filter 0 (none)."""
    color_type = {1: 0, 3: 2, 4: 6}[channels]
    raw = b"".join(
        b"\x00" + pixels[y * stride : y * stride + width * channels] for y in range(height)
    )

    def chunk(kind: bytes, payload: bytes) -> bytes:
        crc = zlib.crc32(kind + payload) & 0xFFFFFFFF
        return struct.pack(">I", len(payload)) + kind + payload + struct.pack(">I", crc)

    header = struct.pack(">IIBBBBB", width, height, 8, color_type, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(raw, 6))
        + chunk(b"IEND", b"")
    )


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

    def render(self, index: int, dpi: int) -> bytes:
        bitmap = self._document[index - 1].render(scale=dpi / 72, rev_byteorder=True)
        try:
            return encode_png(
                bytes(bitmap.buffer), bitmap.width, bitmap.height, bitmap.stride, bitmap.n_channels
            )
        finally:
            bitmap.close()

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
