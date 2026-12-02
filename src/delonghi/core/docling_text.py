"""Full document text from `docling.json`, shared by P7, P8 and P12.

The text is the concatenation, in reading order, of every block's text (blocks
joined by `"\\n"`); not normative, `SPEC.md` does not fix a join rule.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from delonghi.core.models.extraction import BlockType, ExtractedPage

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


@dataclass(frozen=True)
class BlockSpan:
    """One block's own character range within `document_text_and_page_starts`'s full
    text (P12: paragraph and table boundaries for chunking)."""

    text: str
    type: BlockType
    page: int
    char_start: int
    char_end: int


def document_block_spans(pages: Sequence[ExtractedPage]) -> list[BlockSpan]:
    """Every block, in the same reading order and with the same `"\\n"` join rule as
    `document_text_and_page_starts`, with its own character range in that full text."""
    spans: list[BlockSpan] = []
    offset = 0
    first = True
    for page in sorted(pages, key=lambda p: p.index):
        for block in page.blocks:
            if not first:
                offset += 1
            first = False
            start = offset
            end = start + len(block.text)
            spans.append(
                BlockSpan(
                    text=block.text,
                    type=block.type,
                    page=page.index,
                    char_start=start,
                    char_end=end,
                )
            )
            offset = end
    return spans
