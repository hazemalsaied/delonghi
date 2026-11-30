"""`ImageProcessor` port: image operations outside the core (ARCH-34, ADR-026)."""

from __future__ import annotations

from typing import Protocol, runtime_checkable


@runtime_checkable
class ImageProcessor(Protocol):
    def size(self, image: bytes) -> tuple[int, int]:
        """`(width, height)` in pixels; `ImageInvalidError` for unreadable bytes."""
        ...

    def to_webp(self, image: bytes, *, height: int) -> bytes:
        """WebP of the image scaled to `height` pixels, aspect ratio kept (P2-02)."""
        ...

    def crop(self, image: bytes, *, left: float, top: float, right: float, bottom: float) -> bytes:
        """PNG of the region given as fractions of the width and height (P2-04)."""
        ...
