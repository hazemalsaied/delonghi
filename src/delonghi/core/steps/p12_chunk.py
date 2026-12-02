"""P12 — `chunk`: hybrid chunking within leaf-node boundaries (P12-01 to P12-08,
GEN-01, ADR-011).

`SPEC.md`'s P12-07 recommends Docling's `HybridChunker` ("DEVRAIT"), but by this
step the original `DoclingDocument` no longer exists: P5 already flattens it into
our own `ExtractedPage`/`ExtractedBlock` model and never persists it, and
re-converting the PDF again here would be redundant and a layering violation (a step
reading the raw document instead of another step's artifact). The ticket's own notes
explicitly allow a homemade chunker that satisfies every requirement, which is what
this module is: block boundaries from `docling.json` stand in for Docling's own
paragraph/table boundaries (P5 already segments text at that granularity), and a
simple sentence splitter only kicks in for a single block too large to fit alone.

Algorithm, per leaf node of `tree.json` (P12-01 — chunking never crosses a node
boundary): blocks fully inside the node's character range become "units" (a table is
always its own, unsplittable unit; an oversized text block is split into sentences).
Units are packed greedily into chunks of at most `max_tokens` (P12-02); a table unit
always starts a new chunk and forms it alone, flagged `oversized` only if the table
itself exceeds `max_tokens` (P12-03). Consecutive chunks of the same node share an
`overlap_tokens`-sized tail of trailing whole units (not sentence fragments), never
carried across a table (P12-02). `node_path` (titles from the root) is read from
`tree.json`; `unit_id` is the P8 plan unit, if any, covering this node (`plan.json`).
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Sequence
from dataclasses import dataclass

from delonghi.core.artifacts import read_model, write_jsonl
from delonghi.core.config import ChunkConfig
from delonghi.core.docling_text import BlockSpan, document_block_spans
from delonghi.core.models import (
    BlockType,
    Chunk,
    DoclingExtraction,
    RightsLevel,
    StructureTree,
    SummaryPlan,
    SummaryPlanResult,
)
from delonghi.core.models.structure import Node
from delonghi.core.steps.base import StepContext, StepResult
from delonghi.core.text.normalize import normalize
from delonghi.core.tokens import count_tokens

STEP_ID = "P12"
CHUNKS_FILE = "chunks.jsonl"

_SENTENCE_END = re.compile(r"[^.!?؟۔]*[.!?؟۔]+(?=\s|$)")


@dataclass(frozen=True)
class _Unit:
    text: str
    tokens: int
    char_start: int
    char_end: int
    page: int
    is_table: bool


def _leaves(roots: Sequence[Node]) -> list[Node]:
    leaves: list[Node] = []
    for node in roots:
        if node.children:
            leaves.extend(_leaves(node.children))
        else:
            leaves.append(node)
    return leaves


def _path_titles(roots: Sequence[Node], target_id: str) -> list[str]:
    def walk(nodes: Sequence[Node], stack: list[str]) -> list[str] | None:
        for node in nodes:
            path = [*stack, node.title]
            if node.id == target_id:
                return path
            found = walk(node.children, path)
            if found is not None:
                return found
        return None

    return walk(roots, []) or []


def _unit_of(plan: SummaryPlan, node_id: str) -> str | None:
    return next((unit.id for unit in plan.units if node_id in unit.nodes), None)


def _sentence_spans(text: str) -> list[tuple[int, int]]:
    """Non-overlapping spans covering `text` exactly, split after sentence-ending
    punctuation; the remainder (no terminal punctuation) is its own last span."""
    spans: list[tuple[int, int]] = []
    pos = 0
    for match in _SENTENCE_END.finditer(text):
        if match.end() > pos:
            spans.append((pos, match.end()))
            pos = match.end()
    if pos < len(text):
        spans.append((pos, len(text)))
    return spans


def _node_units(spans: Sequence[BlockSpan], node: Node, max_tokens: int) -> list[_Unit]:
    units: list[_Unit] = []
    for span in spans:
        if span.char_start < node.char_start or span.char_end > node.char_end or not span.text:
            continue
        if span.type is BlockType.TABLE:
            units.append(
                _Unit(
                    span.text,
                    count_tokens(span.text),
                    span.char_start,
                    span.char_end,
                    span.page,
                    True,
                )
            )
            continue
        tokens = count_tokens(span.text)
        if tokens <= max_tokens:
            units.append(_Unit(span.text, tokens, span.char_start, span.char_end, span.page, False))
            continue
        for local_start, local_end in _sentence_spans(span.text):
            piece = span.text[local_start:local_end]
            units.append(
                _Unit(
                    piece,
                    count_tokens(piece),
                    span.char_start + local_start,
                    span.char_start + local_end,
                    span.page,
                    False,
                )
            )
    return units


def _pack(units: Sequence[_Unit], max_tokens: int, overlap_tokens: int) -> list[list[_Unit]]:
    """P12-02/P12-03: greedy packing; a table always starts and ends its own chunk,
    never carrying overlap across it."""
    chunks: list[list[_Unit]] = []
    current: list[_Unit] = []
    current_tokens = 0

    def seed_from_previous() -> tuple[list[_Unit], int]:
        seed: list[_Unit] = []
        tokens = 0
        for unit in reversed(chunks[-1]):
            if tokens >= overlap_tokens:
                break
            seed.insert(0, unit)
            tokens += unit.tokens
        return seed, tokens

    for unit in units:
        if unit.is_table:
            if current:
                chunks.append(current)
            chunks.append([unit])
            current, current_tokens = [], 0
            continue
        if current_tokens + unit.tokens > max_tokens and current:
            chunks.append(current)
            current, current_tokens = seed_from_previous()
        current.append(unit)
        current_tokens += unit.tokens
    if current:
        chunks.append(current)
    return chunks


def _chunk_id(node_id: str, index: int, text_hash: str) -> str:
    """P12-06: stable while `node_id`, position in node and `text_hash` are unchanged."""
    return f"{node_id}:{index:03d}:{text_hash[:12]}"


def _chunk_from_group(
    group: Sequence[_Unit],
    *,
    index: int,
    node: Node,
    node_path: list[str],
    unit_id: str | None,
    slug: str,
    version: int,
    language: str,
    rights_level: RightsLevel,
    inject_titles: bool,
    max_tokens: int,
) -> Chunk:
    text = "\n".join(unit.text for unit in group)
    text_hash = hashlib.sha256(normalize(text).encode()).hexdigest()
    text_with_titles = f"{' > '.join(node_path)} > {text}" if inject_titles and node_path else text
    is_table = len(group) == 1 and group[0].is_table
    tokens = sum(unit.tokens for unit in group)
    return Chunk(
        id=_chunk_id(node.id, index, text_hash),
        slug=slug,
        version=version,
        node_id=node.id,
        node_path=node_path,
        unit_id=unit_id,
        page_start=min(unit.page for unit in group),
        page_end=max(unit.page for unit in group),
        char_start=min(unit.char_start for unit in group),
        char_end=max(unit.char_end for unit in group),
        tokens=tokens,
        language=language,
        text=text,
        text_with_titles=text_with_titles,
        text_hash=text_hash,
        rights_level=rights_level,
        oversized=is_table and tokens > max_tokens,
    )


class ChunkStep:
    id = STEP_ID
    name = "chunk"
    depends_on: tuple[str, ...] = ("P5", "P7", "P8")

    def run(self, ctx: StepContext) -> StepResult:
        settings: ChunkConfig = ctx.config.steps.chunk
        docling = read_model(ctx.storage, ctx.artifact_of("P5", "docling.json"), DoclingExtraction)
        tree = read_model(ctx.storage, ctx.artifact_of("P7", "tree.json"), StructureTree)
        plan_result = read_model(ctx.storage, ctx.artifact_of("P8", "plan.json"), SummaryPlanResult)
        spans = document_block_spans(docling.pages)

        book = ctx.ports.state_store.get_book(ctx.slug)
        language = (book.main_language if book is not None else None) or "und"
        rights_level = book.rights_level if book is not None else RightsLevel.COPYRIGHTED

        chunks: list[Chunk] = []
        for node in _leaves(tree.roots):
            if node.char_end <= node.char_start:
                continue
            units = _node_units(spans, node, settings.max_tokens)
            if not units:
                continue
            node_path = _path_titles(tree.roots, node.id)
            unit_id = _unit_of(plan_result.plan, node.id)
            for index, group in enumerate(
                _pack(units, settings.max_tokens, settings.overlap_tokens)
            ):
                chunks.append(
                    _chunk_from_group(
                        group,
                        index=index,
                        node=node,
                        node_path=node_path,
                        unit_id=unit_id,
                        slug=ctx.slug,
                        version=ctx.version,
                        language=language,
                        rights_level=rights_level,
                        inject_titles=settings.inject_titles,
                        max_tokens=settings.max_tokens,
                    )
                )

        path = ctx.artifact(CHUNKS_FILE)
        write_jsonl(ctx.storage, path, chunks)
        if book is not None:
            ctx.ports.state_store.save_book(
                book.model_copy(update={"chunks_uri": path, "chunk_count": len(chunks)})
            )
        return StepResult(artifacts=[path])
