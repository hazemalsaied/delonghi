"""Flow text cleanup for P5: dehyphenation, NFC, repeated header/footer blocks,
printed page numbers (P5-04 to P5-06).

Blocks are classified as header/footer by their vertical position alone (`bbox`, a
fraction of the page), not by their Docling label: a block is only dropped from the
reading flow when its normalized text also repeats on at least one other page.
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from collections.abc import Sequence

from delonghi.core.models.enums import NumberingSystem
from delonghi.core.models.extraction import BoundingBox, ExtractedBlock, ExtractedPage
from delonghi.core.text.normalize import normalize
from delonghi.core.text.numerals import parse_page_number

HEADER_ZONE = 0.1
"""Top fraction of the page height considered a header."""
FOOTER_ZONE = 0.9
"""Blocks whose bottom edge is below this fraction of the page height are a footer."""

_HYPHEN_LINEBREAK = re.compile(r"(\w)-\n(\w)", re.UNICODE)


def dehyphenate(text: str) -> str:
    """Rejoins a word split by a hyphen at the end of a line (P5-06)."""
    return _HYPHEN_LINEBREAK.sub(r"\1\2", text)


def clean_text(text: str) -> str:
    """Dehyphenates, then normalizes to Unicode NFC (P5-06)."""
    return unicodedata.normalize("NFC", dehyphenate(text))


def _in_edge_zone(bbox: BoundingBox) -> bool:
    return bbox.top <= HEADER_ZONE or bbox.bottom >= FOOTER_ZONE


def _page_number_in(blocks: Sequence[ExtractedBlock]) -> tuple[str, NumberingSystem, int] | None:
    for block in blocks:
        raw = block.text.strip()
        value, system = parse_page_number(raw)
        if value is not None:
            return raw, system, value
    return None


def find_printed_page_number(
    blocks: Sequence[ExtractedBlock],
) -> tuple[str, NumberingSystem, int] | None:
    """The printed page number among the header/footer-zone blocks of one page (P5-05).

    Printed page numbers sit in the footer far more often than in the header (a running
    header is more often a title or chapter name), so the footer zone is checked first
    when a page has a numeric-looking block in both: this tie-break is deterministic and
    does not depend on the order Docling returns blocks in.
    """
    footer = [b for b in blocks if b.bbox.bottom >= FOOTER_ZONE]
    header = [b for b in blocks if b.bbox.top <= HEADER_ZONE]
    return _page_number_in(footer) or _page_number_in(header)


def remove_repeated_blocks(pages: Sequence[ExtractedPage]) -> list[ExtractedPage]:
    """Drops header/footer-zone blocks whose normalized text repeats on at least two
    pages (P5-04). A header/footer-zone block that never repeats elsewhere is kept,
    since it is then not distinguishable from legitimate content near the page edge.
    """
    counts: Counter[str] = Counter()
    for page in pages:
        for key in {normalize(b.text) for b in page.blocks if _in_edge_zone(b.bbox)}:
            counts[key] += 1
    repeated = {key for key, n in counts.items() if n >= 2}
    return [
        page.model_copy(
            update={
                "blocks": [
                    block
                    for block in page.blocks
                    if not (_in_edge_zone(block.bbox) and normalize(block.text) in repeated)
                ]
            }
        )
        for page in pages
    ]
