"""Tests de l'adaptateur `Pypdfium2Reader` (ARCH-33) sur des PDF générés, sans corpus."""

from __future__ import annotations

import struct

import pytest

from delonghi.adapters.local.pdf_reader import Pypdfium2Reader
from delonghi.core.errors import PdfEncryptedError, PdfInvalidError
from delonghi.core.pdf_metadata import find_xmp_packet, xmp_title
from delonghi.core.ports import PdfReader
from tests.fakes.pdf_builder import OutlineSpec, build_pdf

TEXT = "Le petit prince etait assis sur une pierre et regardait le desert."


def test_reader_satisfies_port() -> None:
    """Vérifie ARCH-33 : l'adaptateur pypdfium2 implémente le port `PdfReader`."""
    assert isinstance(Pypdfium2Reader(), PdfReader)


def test_pages_text_outline_info_and_xmp() -> None:
    """Vérifie ARCH-33, P0-03, P0-04 : pages, dimensions, texte, signets, Info et XMP."""
    data = build_pdf(
        [TEXT, ""],
        outline=[OutlineSpec("Chapitre 1", 1, [OutlineSpec("Section 1.1", 2)])],
        info={"Title": "Le Petit Prince", "Author": "Saint-Exupery", "Subject": ""},
        xmp_title="Le Petit Prince (XMP)",
    )
    document = Pypdfium2Reader().open(data)
    try:
        assert document.page_count == 2
        page = document.page_info(1)
        assert (page.index, round(page.width), round(page.height)) == (1, 595, 842)
        assert "petit prince" in document.page_text(1)
        assert document.page_text(2).strip() == ""
        assert [(b.title, b.level, b.page) for b in document.outline()] == [
            ("Chapitre 1", 1, 1),
            ("Section 1.1", 2, 2),
        ]
        assert document.info() == {"Title": "Le Petit Prince", "Author": "Saint-Exupery"}
        assert xmp_title(document.xmp()) == "Le Petit Prince (XMP)"
    finally:
        document.close()


def test_render_produces_a_valid_png() -> None:
    """Vérifie ARCH-33 : une page est rendue en PNG à la résolution demandée."""
    document = Pypdfium2Reader().open(build_pdf([TEXT], width=144, height=72))
    try:
        png = document.render(1, dpi=144)
    finally:
        document.close()

    assert png.startswith(b"\x89PNG\r\n\x1a\n")
    width, height = struct.unpack(">II", png[16:24])
    assert (width, height) == (288, 144)


def test_encrypted_pdf_is_refused() -> None:
    """Vérifie P0-06 : un PDF chiffré sans mot de passe lève `PDF_ENCRYPTED`."""
    with pytest.raises(PdfEncryptedError) as excinfo:
        Pypdfium2Reader().open(build_pdf([TEXT], encrypted=True))
    assert excinfo.value.code == "PDF_ENCRYPTED"


def test_invalid_pdf_is_refused() -> None:
    """Vérifie ARCH-33 : un fichier qui n'est pas un PDF lève `PDF_INVALID`."""
    with pytest.raises(PdfInvalidError):
        Pypdfium2Reader().open(b"not a pdf at all")


def test_xmp_helpers() -> None:
    """Vérifie P0-04, NAM-02 : paquet XMP trouvé dans les octets ; titre `x-default` préféré ; XMP invalide ignoré."""
    assert find_xmp_packet(b"no metadata here") is None
    assert xmp_title(None) is None
    assert xmp_title("<x:xmpmeta xmlns:x='adobe:ns:meta/'><broken") is None
    packet = find_xmp_packet(build_pdf(["x"], xmp_title="Titre"))
    assert packet is not None and xmp_title(packet) == "Titre"
    no_title = '<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"/></x:xmpmeta>'
    assert xmp_title(no_title) is None


def test_render_webp_at_width_and_image_coverage() -> None:
    """Vérifie ARCH-33, P1-04, P1-07 : rendu WebP à une largeur donnée ; une page de texte n'a pas d'image."""
    document = Pypdfium2Reader().open(build_pdf([TEXT], width=600, height=800))
    try:
        webp = document.render(1, width=300, image_format="webp")
        coverage = document.image_coverage(1)
    finally:
        document.close()

    assert webp[:4] == b"RIFF" and webp[8:12] == b"WEBP"
    from io import BytesIO

    from PIL import Image

    assert Image.open(BytesIO(webp)).size == (300, 400)
    assert coverage == 0.0


def test_full_page_image_coverage() -> None:
    """Vérifie P1-04, ARCH-33 : une image dessinée sur toute la page donne une couverture d'au moins 85 %."""
    from delonghi.core.steps.p1_preanalysis.descriptors import FULL_PAGE_IMAGE

    document = Pypdfium2Reader().open(build_pdf([""], full_page_image=True))
    try:
        assert document.image_coverage(1) >= FULL_PAGE_IMAGE
    finally:
        document.close()


def test_render_needs_dpi_or_width() -> None:
    """Vérifie ARCH-33 : le rendu exige une résolution ou une largeur."""
    document = Pypdfium2Reader().open(build_pdf([TEXT]))
    try:
        with pytest.raises(ValueError):
            document.render(1)
    finally:
        document.close()


def test_image_xmp_is_never_taken_for_the_document_xmp() -> None:
    """Vérifie NAM-02, NAM-05, P0-04 : seul le XMP du catalogue compte ; celui d'une image (logo) est ignoré."""
    both = Pypdfium2Reader().open(
        build_pdf([TEXT], xmp_title="Le vrai titre", image_xmp_title="logo-tampon")
    )
    logo_only = Pypdfium2Reader().open(build_pdf([TEXT], image_xmp_title="logo-tampon"))
    try:
        assert xmp_title(both.xmp()) == "Le vrai titre"
        assert logo_only.xmp() is None
    finally:
        both.close()
        logo_only.close()
