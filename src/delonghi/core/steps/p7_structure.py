"""P7 — `structure`: the document tree, built from the verified TOC (P7-01 to P7-08).

The document's full text is the concatenation, in reading order, of every block's
text from `docling.json` (blocks joined by `"\\n"`; not normative, documented here
since `SPEC.md` does not fix a join rule). Each verified entry (P6) anchors a node at
the character position of its matched title (`TocEntry.matched_text`, searched from
its matched page onward, P6-01); a node's content spans until the next entry whose
level is lower or equal (P7-02), built with a level-ordered stack so a node closes
exactly when that next entry is reached, at any depth. `tokens_own` is defined as
`tokens_total` minus the sum of direct children's `tokens_total` (P7-05): this always
satisfies the required invariant exactly, even though BPE tokenization is not strictly
additive over concatenation, which a direct slice-based count could violate at a
child boundary.

`_locate` only accepts a match at a word boundary (`_find_at_word_boundary`): a mid-word
cut is exactly where BPE tokenization stops being additive over concatenation, which
could otherwise make a child's measured `tokens_total` push the arithmetic `tokens_own`
of its parent negative. `tokens_own` is still clamped to 0 as a cheap defense in depth,
since `Node.tokens_own` requires `ge=0` and a heuristic position is never proven safe
for every possible title text.

An `article` (P7-08) skips the TOC entirely: the tree is a single `other` root over
the whole document, with Docling's own `TITLE` blocks optionally kept as flat,
non-summarizable children (for the later chunking of P12).

A `TocEntry` without a match (`status: missing`, no `pdf_page`) cannot anchor a node
position and is left out of the tree — not specified by `SPEC.md`, a documented
limitation like P5's caption/footnote heuristics.
"""

from __future__ import annotations

from collections.abc import Sequence

from delonghi.core.artifacts import read_model, write_json
from delonghi.core.models import (
    DoclingExtraction,
    DocumentKind,
    ExtractedPage,
    NodeKind,
    TocEntry,
    TocEntryStatus,
    VerifiedToc,
)
from delonghi.core.models.extraction import BlockType
from delonghi.core.models.structure import Node, StructureTree
from delonghi.core.steps.base import StepContext, StepResult
from delonghi.core.tokens import count_tokens

STEP_ID = "P7"
TREE_FILE = "tree.json"

_NOT_SUMMARIZABLE = (NodeKind.BIBLIOGRAPHY, NodeKind.INDEX)
PageStarts = Sequence[tuple[int, int]]


def _document_text_and_page_starts(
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


def _page_at(offset: int, page_starts: PageStarts) -> int:
    page = page_starts[0][1]
    for start, index in page_starts:
        if start <= offset:
            page = index
        else:
            break
    return page


def _anchor(page: int, page_starts: PageStarts) -> int:
    return next((start for start, index in page_starts if index == page), 0)


def _find_at_word_boundary(haystack: str, needle: str, start: int) -> int:
    """Like `str.find`, but only a match flanked by non-alphanumeric characters (or the
    text's edges) counts: cl100k_base's pre-tokenizer already splits on such boundaries,
    so cutting there cannot break a BPE merge the way a mid-word cut could (P7-05)."""
    pos = start
    while (idx := haystack.find(needle, pos)) != -1:
        before_ok = idx == 0 or not haystack[idx - 1].isalnum()
        after = idx + len(needle)
        after_ok = after >= len(haystack) or not haystack[after].isalnum()
        if before_ok and after_ok:
            return idx
        pos = idx + 1
    return -1


def _locate(text: str | None, page: int, full_text: str, page_starts: PageStarts) -> int:
    anchor = _anchor(page, page_starts)
    if text:
        pos = _find_at_word_boundary(full_text, text, anchor)
        if pos != -1:
            return pos
        pos = _find_at_word_boundary(full_text, text, 0)
        if pos != -1:
            return pos
    return anchor


def _new_node(
    *,
    kind: NodeKind,
    title: str,
    level: int,
    toc_entry_id: str | None,
    page: int,
    char_start: int,
) -> Node:
    return Node(
        id="",
        kind=kind,
        title=title,
        level=level,
        toc_entry_id=toc_entry_id,
        page_start=page,
        page_end=page,
        char_start=char_start,
        char_end=char_start,
        tokens_own=0,
        tokens_total=0,
        summarizable=kind not in _NOT_SUMMARIZABLE,
    )


def _close(node: Node, end: int, page_starts: PageStarts) -> None:
    node.char_end = end
    node.page_end = _page_at(max(end - 1, node.char_start), page_starts)


def _build_tree(entries: Sequence[TocEntry], full_text: str, page_starts: PageStarts) -> list[Node]:
    usable = [
        e for e in entries if e.status is not TocEntryStatus.MISSING and e.pdf_page is not None
    ]
    roots: list[Node] = []
    stack: list[Node] = []
    for entry in usable:
        char_start = _locate(entry.matched_text, entry.pdf_page, full_text, page_starts)  # type: ignore[arg-type]
        while stack and stack[-1].level >= entry.level:
            _close(stack.pop(), char_start, page_starts)
        node = _new_node(
            kind=entry.kind or NodeKind.OTHER,
            title=entry.title,
            level=entry.level,
            toc_entry_id=entry.id,
            page=entry.pdf_page,  # type: ignore[arg-type]
            char_start=char_start,
        )
        (stack[-1].children if stack else roots).append(node)
        stack.append(node)
    for node in reversed(stack):
        _close(node, len(full_text), page_starts)
    return roots


def _with_front_matter(roots: list[Node], page_starts: PageStarts) -> list[Node]:
    """P7-06: content before the first entry becomes a `front_matter` node."""
    if not roots or roots[0].char_start == 0:
        return roots
    front = _new_node(
        kind=NodeKind.FRONT_MATTER,
        title="",
        level=roots[0].level,
        toc_entry_id=None,
        page=page_starts[0][1],
        char_start=0,
    )
    _close(front, roots[0].char_start, page_starts)
    return [front, *roots]


def _article_tree(
    pages: Sequence[ExtractedPage], full_text: str, page_starts: PageStarts
) -> list[Node]:
    """P7-08: a single `other` root; Docling's titles kept as flat, non-summarizable
    children, for the later chunking of P12."""
    root = _new_node(
        kind=NodeKind.OTHER,
        title="",
        level=1,
        toc_entry_id=None,
        page=page_starts[0][1] if page_starts else 1,
        char_start=0,
    )
    _close(root, len(full_text), page_starts)
    titles = [
        (block.page, block.text)
        for page in sorted(pages, key=lambda p: p.index)
        for block in page.blocks
        if block.type is BlockType.TITLE
    ]
    for i, (page, text) in enumerate(titles):
        start = _locate(text, page, full_text, page_starts)
        end = (
            _locate(titles[i + 1][1], titles[i + 1][0], full_text, page_starts)
            if i + 1 < len(titles)
            else len(full_text)
        )
        child = _new_node(
            kind=NodeKind.OTHER,
            title=text,
            level=root.level + 1,
            toc_entry_id=None,
            page=page,
            char_start=start,
        )
        child.summarizable = False
        _close(child, end, page_starts)
        root.children.append(child)
    return [root]


def _fill_tokens(nodes: Sequence[Node], full_text: str) -> None:
    for node in nodes:
        _fill_tokens(node.children, full_text)
        node.tokens_total = count_tokens(full_text[node.char_start : node.char_end])
        node.tokens_own = max(node.tokens_total - sum(c.tokens_total for c in node.children), 0)


def _assign_ids(nodes: Sequence[Node], prefix: str) -> None:
    for i, node in enumerate(nodes, start=1):
        node.id = f"{prefix}/n{i:02d}"
        _assign_ids(node.children, node.id)


class StructureStep:
    id = STEP_ID
    name = "structure"
    depends_on: tuple[str, ...] = ("P5", "P6")

    def run(self, ctx: StepContext) -> StepResult:
        docling = read_model(ctx.storage, ctx.artifact_of("P5", "docling.json"), DoclingExtraction)
        full_text, page_starts = _document_text_and_page_starts(docling.pages)

        book = ctx.ports.state_store.get_book(ctx.slug)
        if book is not None and book.document_kind is DocumentKind.ARTICLE:
            roots = _article_tree(docling.pages, full_text, page_starts)
        else:
            verified = read_model(ctx.storage, ctx.artifact_of("P6", "verified.json"), VerifiedToc)
            roots = _with_front_matter(
                _build_tree(verified.entries, full_text, page_starts), page_starts
            )

        _fill_tokens(roots, full_text)
        _assign_ids(roots, ctx.slug)

        path = ctx.artifact(TREE_FILE)
        write_json(
            ctx.storage, path, StructureTree(slug=ctx.slug, version=ctx.version, roots=roots)
        )
        return StepResult(artifacts=[path])
