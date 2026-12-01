"""Tests du nettoyage du flux de texte de P5 : recollage, NFC, en-têtes/pieds de page,
numéros de page imprimés (P5-04 à P5-06)."""

from __future__ import annotations

import unicodedata

import pytest

from delonghi.core.models import BoundingBox, ExtractedBlock, ExtractedPage, NumberingSystem
from delonghi.core.text.cleanup import (
    clean_text,
    dehyphenate,
    find_printed_page_number,
    remove_repeated_blocks,
)

HEADER_BOX = BoundingBox(left=0.1, top=0.02, right=0.9, bottom=0.06)
FOOTER_BOX = BoundingBox(left=0.1, top=0.94, right=0.9, bottom=0.98)
BODY_BOX = BoundingBox(left=0.1, top=0.3, right=0.9, bottom=0.6)


def _block(
    text: str, bbox: BoundingBox, *, page: int = 1, type: str = "paragraph"
) -> ExtractedBlock:
    return ExtractedBlock.model_validate({"type": type, "text": text, "page": page, "bbox": bbox})


# --- P5-06 : recollage des mots coupés, normalisation NFC ----------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("démo-\ncratie", "démocratie"),
        ("inter-\nnational", "international"),
        ("avant-garde", "avant-garde"),  # trait d'union hors fin de ligne : conservé
        ("ligne un\nligne deux", "ligne un\nligne deux"),  # pas de trait d'union : inchangé
    ],
)
def test_dehyphenate_rejoins_words_split_at_line_end(raw: str, expected: str) -> None:
    """Vérifie P5-06 : un mot coupé par un trait d'union en fin de ligne est recollé."""
    assert dehyphenate(raw) == expected


def test_clean_text_normalizes_to_nfc() -> None:
    """Vérifie P5-06 : le texte nettoyé est normalisé en Unicode NFC."""
    decomposed = "e" + "́" + "tude"  # "é" en forme décomposée (NFD)
    assert not unicodedata.is_normalized("NFC", decomposed)

    result = clean_text(decomposed)

    assert result == "étude"
    assert unicodedata.is_normalized("NFC", result)


def test_clean_text_dehyphenates_then_normalizes() -> None:
    """Vérifie P5-06 : recollage et normalisation NFC s'appliquent ensemble."""
    decomposed_democracy = "démo-\ncratie"  # é décomposé, coupé en fin de ligne
    assert clean_text(decomposed_democracy) == "démocratie"


# --- P5-04 : en-têtes et pieds de page répétés ----------------------------------------------------


def test_identical_repeated_header_is_removed_from_every_page() -> None:
    """Vérifie P5-04 : un bloc identique répété en haut de chaque page (en-tête) est retiré du flux."""
    pages = [
        ExtractedPage(
            index=i,
            engine="text_layer",
            confidence=1.0,
            blocks=[
                _block("Le Petit Prince", HEADER_BOX, page=i, type="title"),
                _block(f"Texte de la page {i}.", BODY_BOX, page=i),
            ],
        )
        for i in range(1, 6)
    ]

    cleaned = remove_repeated_blocks(pages)

    for page in cleaned:
        texts = [b.text for b in page.blocks]
        assert "Le Petit Prince" not in texts
        assert f"Texte de la page {page.index}." in texts


def test_identical_repeated_footer_is_removed_from_every_page() -> None:
    """Vérifie P5-04 : un pied de page identique répété est retiré du flux."""
    pages = [
        ExtractedPage(
            index=i,
            engine="text_layer",
            confidence=1.0,
            blocks=[
                _block(f"Corps de la page {i}.", BODY_BOX, page=i),
                _block("© Éditions Gallimard", FOOTER_BOX, page=i),
            ],
        )
        for i in range(1, 5)
    ]

    cleaned = remove_repeated_blocks(pages)

    for page in cleaned:
        assert "© Éditions Gallimard" not in [b.text for b in page.blocks]


def test_one_off_block_in_the_header_zone_is_kept() -> None:
    """Vérifie P5-04 : un bloc non répété situé en zone d'en-tête n'est pas retiré."""
    pages = [
        ExtractedPage(
            index=i,
            engine="text_layer",
            confidence=1.0,
            blocks=[_block(f"Corps de la page {i}.", BODY_BOX, page=i)],
        )
        for i in range(1, 5)
    ]
    pages[2] = pages[2].model_copy(
        update={
            "blocks": [
                *pages[2].blocks,
                _block("Illustration hors-texte", HEADER_BOX, page=3, type="caption"),
            ]
        }
    )

    cleaned = remove_repeated_blocks(pages)

    assert "Illustration hors-texte" in [b.text for b in cleaned[2].blocks]


def test_body_text_is_never_removed_even_if_repeated() -> None:
    """Vérifie P5-04 : un texte répété mais situé dans le corps de page n'est pas un en-tête ou un pied de page."""
    pages = [
        ExtractedPage(
            index=i,
            engine="text_layer",
            confidence=1.0,
            blocks=[_block("Et le renard se taisait.", BODY_BOX, page=i)],
        )
        for i in range(1, 5)
    ]

    cleaned = remove_repeated_blocks(pages)

    for page in cleaned:
        assert "Et le renard se taisait." in [b.text for b in page.blocks]


# --- P5-05 : numéros de page imprimés -------------------------------------------------------------


def test_finds_an_arabic_page_number_in_the_footer() -> None:
    """Vérifie P5-05 : un numéro de page arabe en pied de page est reconnu avec son système."""
    blocks = [_block("Corps de texte.", BODY_BOX), _block("12", FOOTER_BOX)]

    found = find_printed_page_number(blocks)

    assert found == ("12", NumberingSystem.ARABIC, 12)


def test_finds_a_roman_page_number_in_the_header() -> None:
    """Vérifie P5-05 : un numéro de page romain en en-tête est reconnu avec son système."""
    blocks = [_block("vii", HEADER_BOX), _block("Corps de texte.", BODY_BOX)]

    found = find_printed_page_number(blocks)

    assert found == ("vii", NumberingSystem.ROMAN, 7)


def test_a_digit_only_block_in_the_body_is_not_a_page_number() -> None:
    """Vérifie P5-05 : un bloc numérique situé dans le corps de page n'est pas pris pour un numéro de page."""
    blocks = [_block("12", BODY_BOX)]

    assert find_printed_page_number(blocks) is None


def test_non_numeric_running_footer_is_not_a_page_number() -> None:
    """Vérifie P5-05 : un pied de page récurrent mais non numérique n'est pas un numéro de page."""
    blocks = [_block("Chapitre 3", FOOTER_BOX)]

    assert find_printed_page_number(blocks) is None


def test_no_header_or_footer_block_gives_no_page_number() -> None:
    """Vérifie P5-05 : sans bloc en zone d'en-tête ou de pied de page, aucun numéro n'est trouvé."""
    assert find_printed_page_number([_block("Corps de texte.", BODY_BOX)]) is None
    assert find_printed_page_number([]) is None


def test_footer_number_wins_over_an_unrelated_header_number() -> None:
    """Vérifie P5-05 : si l'en-tête et le pied de page portent chacun un nombre, celui du pied
    de page est retenu (emplacement le plus courant du numéro de page imprimé)."""
    blocks = [_block("3", HEADER_BOX), _block("47", FOOTER_BOX)]

    found = find_printed_page_number(blocks)

    assert found == ("47", NumberingSystem.ARABIC, 47)
