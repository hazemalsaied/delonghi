"""Tests de l'adaptateur Pillow du port `ImageProcessor` (ARCH-34)."""

from __future__ import annotations

from io import BytesIO

import pytest
from PIL import Image

from delonghi.adapters.local.image_ops import PillowImageProcessor
from delonghi.core.errors import ImageInvalidError
from delonghi.core.ports import ImageProcessor


def _png(width: int, height: int, mode: str = "RGB") -> bytes:
    buffer = BytesIO()
    Image.new(mode, (width, height), "white").save(buffer, format="PNG")
    return buffer.getvalue()


def test_adapter_satisfies_port() -> None:
    """Vérifie ARCH-34 : l'adaptateur Pillow implémente `ImageProcessor`."""
    assert isinstance(PillowImageProcessor(), ImageProcessor)


def test_to_webp_keeps_aspect_ratio() -> None:
    """Vérifie P2-02, ARCH-34 : rendu WebP à la hauteur demandée, proportions conservées."""
    webp = PillowImageProcessor().to_webp(_png(400, 600), height=300)

    image = Image.open(BytesIO(webp))
    assert (image.format, image.size) == ("WEBP", (200, 300))


def test_crop_by_fractions() -> None:
    """Vérifie P2-04, ARCH-34 : recadrage par fractions de la largeur et de la hauteur."""
    processor = PillowImageProcessor()
    cropped = processor.crop(_png(800, 600), left=0.5, top=0.0, right=1.0, bottom=1.0)

    assert processor.size(cropped) == (400, 600)


def test_transparent_and_palette_images_are_accepted() -> None:
    """Vérifie ARCH-34 : les images RGBA et à palette (téléversées) sont acceptées."""
    processor = PillowImageProcessor()
    assert processor.size(processor.to_webp(_png(10, 20, "RGBA"), height=40)) == (20, 40)
    assert processor.size(processor.to_webp(_png(10, 20, "P"), height=20)) == (10, 20)


@pytest.mark.parametrize("call", ["size", "webp", "crop_box"])
def test_invalid_inputs_are_typed_errors(call: str) -> None:
    """Vérifie ARCH-34 : image illisible ou cadre invalide lèvent `IMAGE_INVALID`."""
    processor = PillowImageProcessor()
    with pytest.raises(ImageInvalidError) as excinfo:
        if call == "size":
            processor.size(b"not an image")
        elif call == "webp":
            processor.to_webp(b"", height=10)
        else:
            processor.crop(_png(10, 10), left=0.6, top=0.0, right=0.4, bottom=1.0)
    assert excinfo.value.code == "IMAGE_INVALID"
