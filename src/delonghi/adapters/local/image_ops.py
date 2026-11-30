"""`PillowImageProcessor`: the `ImageProcessor` port on Pillow (ARCH-34, ADR-025, ADR-026)."""

from __future__ import annotations

from io import BytesIO

from PIL import Image, UnidentifiedImageError

from delonghi.core.errors import ImageInvalidError

WEBP_QUALITY = 85


def _open(image: bytes) -> Image.Image:
    try:
        opened = Image.open(BytesIO(image))
        opened.load()
    except (UnidentifiedImageError, OSError) as exc:
        raise ImageInvalidError(f"unreadable image: {exc}") from exc
    return opened.convert("RGBA" if opened.mode in ("RGBA", "LA", "P") else "RGB")


class PillowImageProcessor:
    def size(self, image: bytes) -> tuple[int, int]:
        width, height = _open(image).size
        return width, height

    def to_webp(self, image: bytes, *, height: int) -> bytes:
        source = _open(image)
        width = max(1, round(source.width * height / source.height))
        resized = source.resize((width, height), Image.Resampling.LANCZOS)
        buffer = BytesIO()
        resized.save(buffer, format="WEBP", quality=WEBP_QUALITY, method=4)
        return buffer.getvalue()

    def crop(self, image: bytes, *, left: float, top: float, right: float, bottom: float) -> bytes:
        if not (0 <= left < right <= 1 and 0 <= top < bottom <= 1):
            raise ImageInvalidError(f"invalid crop box {(left, top, right, bottom)}")
        source = _open(image)
        box = (
            round(left * source.width),
            round(top * source.height),
            round(right * source.width),
            round(bottom * source.height),
        )
        buffer = BytesIO()
        source.crop(box).save(buffer, format="PNG")
        return buffer.getvalue()
