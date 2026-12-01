"""Full document text from `docling.json`, shared by P7 and P8.

The text is the concatenation, in reading order, of every block's text (blocks
joined by `"\\n"`); not normative, `SPEC.md` does not fix a join rule.
"""

from __future__ import annotations

from collections.abc import Sequence

from delonghi.core.models.extraction import ExtractedPage

PageStarts = Sequence[tuple[int, int]]


def document_text_and_page_starts(
    pages: Sequence[ExtractedPage],
) -> tuple[str, list[tuple[int, int]]]:
    """Full text and, for each non-empty page in order, the offset of its first block."""
    full_text = ""
    page_starts: list[tuple[int, int]] = []
    for page in sorted(pages, key=lambda p: p.index):
        for i, block in enumerate(page.blocks):
            if full_text:
                full_text += "\n"
            if i == 0:
                page_starts.append((len(full_text), page.index))
            full_text += block.text
    return full_text, page_starts
