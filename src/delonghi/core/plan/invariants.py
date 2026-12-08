"""Summary plan invariants (P8-05) and oversized-leaf splitting (P8-06).

The candidate pool P8 covers is every summarizable node with some own content (its
`tokens_own > 0`, P7's distinction between a node's own text and its children's), at
every depth, in document order (not just leaves): a chapter and its sections are each
counted separately. A purely organizing node (e.g. a `part` with no text of its own
before its first chapter) needs no unit, since there is nothing of its own to
summarize. A parent covering its own leading text and each child covering its own
already splits a node "at its children's boundaries" (P8-06's first clause) for free;
the remaining case `split_leaf` handles is a leaf with no children whose own text
alone still exceeds `max_tokens`, split at paragraph (docling block) boundaries.

`check_and_correct` validates the model's plan against (a) contiguity and (b) part
boundaries (`_is_contiguous_same_part`), (c) exact coverage, and (d) size bounds — a
single node under `min_tokens` is only accepted when merging it with its same-part
neighbour would not fit under `max_tokens` either (so there truly is no groupable
neighbour); otherwise the whole plan is replaced by the deterministic `rebuild`. A
`split` unit is additionally checked, as a group with its siblings sharing the same
`parent_unit` (`_splits_cover_exactly`), to tile that one node's own range exactly —
this matters beyond `split_leaf`'s own output, since a plan revised by hand (P8-08)
could otherwise state inconsistent `char_start`/`char_end` values and silently drop
or duplicate text.

A lone node over `max_tokens` is not itself a violation of (d): the prompt only shows
the model a 100-word excerpt, not enough to place an exact cut, so it is told to hand
such a node over whole, as its own `node` unit, never `split`. Once the rest of the
plan is otherwise valid, `_split_oversized_units` turns that one unit into its
`split_leaf` pieces — a mechanical step, not a correction (`corrected` stays `False`).
"""

from __future__ import annotations

import itertools
from collections.abc import Sequence

from delonghi.core.models.enums import NodeKind, UnitKind
from delonghi.core.models.structure import Node
from delonghi.core.models.summaries import SummaryUnit
from delonghi.core.tokens import count_tokens


def flatten_summarizable(nodes: Sequence[Node]) -> list[Node]:
    """Every summarizable node with some own content, any depth, in document (pre-order)
    order (P8-05c). A node with no own text (e.g. a `part` that is purely an organizing
    container, all of its range covered by its children) needs no unit of its own."""
    flat: list[Node] = []
    for node in nodes:
        if node.summarizable and node.tokens_own > 0:
            flat.append(node)
        flat.extend(flatten_summarizable(node.children))
    return flat


def _collect_parts(nodes: Sequence[Node], current: str | None, out: dict[str, str | None]) -> None:
    for node in nodes:
        out[node.id] = current
        child_part = node.id if node.kind is NodeKind.PART else current
        _collect_parts(node.children, child_part, out)


def part_of(roots: Sequence[Node]) -> dict[str, str | None]:
    """Each node's closest `part`-kind ancestor id, or `None` (P8-05b, P8-07)."""
    out: dict[str, str | None] = {}
    _collect_parts(roots, None, out)
    return out


def _is_contiguous_same_part(
    nodes: Sequence[str], order: dict[str, int], parts: dict[str, str | None]
) -> bool:
    if not nodes or any(n not in order for n in nodes):
        return False
    indices = sorted(order[n] for n in nodes)
    if indices != list(range(indices[0], indices[0] + len(indices))):
        return False
    return len({parts.get(n) for n in nodes}) == 1


def split_leaf(node: Node, full_text: str, max_tokens: int, start_index: int) -> list[SummaryUnit]:
    """P8-06: split one oversized leaf node's own text at paragraph (block) boundaries."""
    text = full_text[node.char_start : node.char_end]
    paragraphs = text.split("\n")
    pieces: list[tuple[int, int]] = []
    offset = node.char_start
    piece_start = offset
    piece_tokens = 0
    for i, para in enumerate(paragraphs):
        para_tokens = count_tokens(para)
        if piece_tokens and piece_tokens + para_tokens > max_tokens:
            pieces.append((piece_start, offset))
            piece_start = offset
            piece_tokens = 0
        piece_tokens += para_tokens
        offset += len(para) + (1 if i < len(paragraphs) - 1 else 0)
    pieces.append((piece_start, node.char_end))
    return [
        SummaryUnit(
            id=f"u{i:02d}",
            kind=UnitKind.SPLIT,
            title=f"{node.title} ({i - start_index + 1}/{len(pieces)})",
            nodes=[node.id],
            tokens=count_tokens(full_text[start:end]),
            rationale="split: node exceeds max_tokens (P8-06)",
            parent_unit=node.id,
            char_start=start,
            char_end=end,
        )
        for i, (start, end) in enumerate(pieces, start=start_index)
    ]


def rebuild(
    roots: Sequence[Node], full_text: str, *, min_tokens: int, max_tokens: int
) -> list[SummaryUnit]:
    """Deterministic fallback plan (P8-05): greedily group consecutive same-part nodes
    until at least `min_tokens`, never crossing a part boundary or exceeding
    `max_tokens`; split a lone oversized leaf (P8-06)."""
    flat = flatten_summarizable(roots)
    parts = part_of(roots)
    units: list[SummaryUnit] = []
    bucket: list[Node] = []
    bucket_tokens = 0
    bucket_part: str | None = None

    def flush() -> None:
        nonlocal bucket, bucket_tokens, bucket_part
        if not bucket:
            return
        if len(bucket) == 1 and bucket_tokens > max_tokens:
            units.extend(split_leaf(bucket[0], full_text, max_tokens, len(units) + 1))
        else:
            kind = UnitKind.NODE if len(bucket) == 1 else UnitKind.AGGREGATE
            units.append(
                SummaryUnit(
                    id=f"u{len(units) + 1:02d}",
                    kind=kind,
                    title=bucket[0].title,
                    nodes=[n.id for n in bucket],
                    tokens=bucket_tokens,
                    rationale="rebuilt: plan invariant violation (P8-05)",
                )
            )
        bucket, bucket_tokens, bucket_part = [], 0, None

    for node in flat:
        part = parts.get(node.id)
        if bucket and (part != bucket_part or bucket_tokens + node.tokens_own > max_tokens):
            flush()
        bucket.append(node)
        bucket_tokens += node.tokens_own
        bucket_part = part
        if bucket_tokens >= min_tokens:
            flush()
    flush()
    return units


def _splits_cover_exactly(
    pieces: Sequence[SummaryUnit], ranges: dict[str, tuple[int, int]]
) -> bool:
    """P8-06, P8-08: a node's split pieces, sorted, must tile its own range exactly —
    no gap, no overlap — so an edited plan cannot silently drop or duplicate text."""
    node_id = pieces[0].nodes[0]
    if node_id not in ranges:
        return False
    node_start, node_end = ranges[node_id]
    ordered = sorted(pieces, key=lambda p: p.char_start)  # type: ignore[arg-type,return-value]
    if ordered[0].char_start != node_start or ordered[-1].char_end != node_end:
        return False
    return all(a.char_end == b.char_start for a, b in itertools.pairwise(ordered))


def _is_valid_plan(
    units: Sequence[SummaryUnit],
    order: dict[str, int],
    tokens_own: dict[str, int],
    parts: dict[str, str | None],
    min_tokens: int,
    max_tokens: int,
    ranges: dict[str, tuple[int, int]],
) -> bool:
    if not units:
        return not order
    splits = [u for u in units if u.kind is UnitKind.SPLIT]
    by_parent: dict[str | None, list[SummaryUnit]] = {}
    for unit in splits:
        if len(unit.nodes) != 1 or unit.char_start is None or unit.char_end is None:
            return False
        by_parent.setdefault(unit.parent_unit, []).append(unit)
    for parent, pieces in by_parent.items():
        if parent is None or any(p.nodes[0] != parent for p in pieces):
            return False
        if not _splits_cover_exactly(pieces, ranges):
            return False

    # One entry per split group (`by_parent`'s keys are already deduplicated by being
    # dict keys), seeded before the loop so a plain `node`/`aggregate` unit covering the
    # same node a split group already covers is caught by the same `seen` check below.
    seen: set[str] = {parent for parent in by_parent if parent is not None}
    for unit in units:
        if unit.kind is UnitKind.SPLIT:
            continue
        if not _is_contiguous_same_part(unit.nodes, order, parts):
            return False
        if any(n in seen for n in unit.nodes):
            return False
        seen.update(unit.nodes)
        # A lone node over max_tokens isn't a violation: the model cannot place an exact
        # cut from a 100-word excerpt, so it is expected to hand it over whole, as its
        # own unit, for `check_and_correct` to split afterward (P8-06).
        if len(unit.nodes) > 1 and sum(tokens_own[n] for n in unit.nodes) > max_tokens:
            return False
    if seen != set(order):
        return False

    non_split = [u for u in units if u.kind is not UnitKind.SPLIT]
    for a, b in itertools.pairwise(non_split):
        if parts.get(a.nodes[-1]) != parts.get(b.nodes[0]):
            continue
        a_tokens = sum(tokens_own[n] for n in a.nodes)
        b_tokens = sum(tokens_own[n] for n in b.nodes)
        if (a_tokens < min_tokens or b_tokens < min_tokens) and a_tokens + b_tokens <= max_tokens:
            return False
    return True


def check_and_correct(
    units: Sequence[SummaryUnit],
    roots: Sequence[Node],
    full_text: str,
    *,
    min_tokens: int,
    max_tokens: int,
) -> tuple[list[SummaryUnit], bool]:
    """P8-05: `(units, corrected)` — the model's plan, with each unit's `tokens` field
    replaced by the exact sum of its covered nodes' `tokens_own` (the model only gave
    its best estimate, from excerpts, not the full text), if it respects every
    invariant with those exact values; otherwise the deterministic `rebuild`."""
    flat = flatten_summarizable(roots)
    order = {node.id: i for i, node in enumerate(flat)}
    tokens_own = {node.id: node.tokens_own for node in flat}
    ranges = {node.id: (node.char_start, node.char_end) for node in flat}
    parts = part_of(roots)

    normalized = [
        unit
        if unit.kind is UnitKind.SPLIT
        else unit.model_copy(update={"tokens": sum(tokens_own.get(n, 0) for n in unit.nodes)})
        for unit in units
    ]
    if _is_valid_plan(normalized, order, tokens_own, parts, min_tokens, max_tokens, ranges):
        node_by_id = {node.id: node for node in flat}
        return _split_oversized_units(normalized, node_by_id, full_text, max_tokens), False
    return rebuild(roots, full_text, min_tokens=min_tokens, max_tokens=max_tokens), True


def _split_oversized_units(
    units: Sequence[SummaryUnit],
    node_by_id: dict[str, Node],
    full_text: str,
    max_tokens: int,
) -> list[SummaryUnit]:
    """Replace a lone node over `max_tokens` with its `split_leaf` pieces (P8-06); every
    other unit, already validated, passes through unchanged."""
    expanded: list[SummaryUnit] = []
    for unit in units:
        if unit.kind is UnitKind.SPLIT or len(unit.nodes) != 1 or unit.tokens <= max_tokens:
            expanded.append(unit)
            continue
        expanded.extend(
            split_leaf(node_by_id[unit.nodes[0]], full_text, max_tokens, len(expanded) + 1)
        )
    return expanded


def validate_plan(
    units: Sequence[SummaryUnit],
    roots: Sequence[Node],
    full_text: str,
    *,
    min_tokens: int,
    max_tokens: int,
) -> list[SummaryUnit] | None:
    """P8-08: the plan with its `tokens` recomputed and its oversized leaves split, or
    `None` if it violates P8-05.

    Unlike `check_and_correct`, this never rebuilds. A plan revised by hand is the
    user's work: replacing it silently by the deterministic plan would discard their
    merges and splits without saying so, so the caller refuses it instead.

    What it does share with `check_and_correct` is everything else, so that a plan
    revised by hand is held to exactly the same standard as one produced by P8:

    - `tokens` is recomputed rather than trusted — from the covered nodes for an
      ordinary unit, and from the text slice for a `split` unit. A client has no reason
      to count tokens, and a wrong count must be neither the reason a correct plan is
      refused nor a way to smuggle an oversized unit past the bounds;
    - a lone node still over `max_tokens` is split at paragraph boundaries (P8-06).
      `_is_valid_plan` tolerates such a node *because* this split follows; returning the
      plan without it would accept a unit P9 cannot summarize.
    """
    flat = flatten_summarizable(roots)
    order = {node.id: i for i, node in enumerate(flat)}
    tokens_own = {node.id: node.tokens_own for node in flat}
    ranges = {node.id: (node.char_start, node.char_end) for node in flat}
    parts = part_of(roots)

    normalized = [_recount(unit, tokens_own, full_text) for unit in units]
    if not _is_valid_plan(normalized, order, tokens_own, parts, min_tokens, max_tokens, ranges):
        return None
    node_by_id = {node.id: node for node in flat}
    return _split_oversized_units(normalized, node_by_id, full_text, max_tokens)


def _recount(unit: SummaryUnit, tokens_own: dict[str, int], full_text: str) -> SummaryUnit:
    """`unit` with its `tokens` recomputed from the document, never from the client."""
    if unit.kind is not UnitKind.SPLIT:
        return unit.model_copy(update={"tokens": sum(tokens_own.get(n, 0) for n in unit.nodes)})
    if unit.char_start is None or unit.char_end is None:
        return unit
    return unit.model_copy(
        update={"tokens": count_tokens(full_text[unit.char_start : unit.char_end])}
    )
