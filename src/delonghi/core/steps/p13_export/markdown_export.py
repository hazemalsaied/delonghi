"""`markdown` export (P13-04): metadata, then the table of contents, then the
content structured by titles — each node immediately followed by its own summary
(if any), in a block quote explicitly labelled as generated (GEN-17's labelling
requirement, carried into this human-readable export).
"""

from __future__ import annotations

from collections.abc import Sequence

from delonghi.core.models import Book, Node, StructureTree, Summary, VerifiedToc
from delonghi.core.models.metadata import ExplicitMetadata

_MAX_HEADING_DEPTH = 6


def _field_value(explicit: ExplicitMetadata, name: str, default: object) -> object:
    field = explicit.fields.get(name)
    return field.value if field is not None else default


def _metadata_section(book: Book, explicit: ExplicitMetadata) -> list[str]:
    title = _field_value(explicit, "title", book.slug)
    authors = _field_value(explicit, "authors", [])
    authors_text = (
        ", ".join(str(a) for a in authors) if isinstance(authors, list) and authors else "?"
    )
    return [
        f"# {title}",
        "",
        f"- **Auteurs** : {authors_text}",
        f"- **Langue** : {book.main_language or 'und'}",
        f"- **Droits** : {book.rights_level.value}",
        "",
    ]


def _toc_section(verified: VerifiedToc) -> list[str]:
    lines = ["## Table des matières", ""]
    lines.extend(f"{'  ' * (entry.level - 1)}- {entry.title}" for entry in verified.entries)
    lines.append("")
    return lines


def _summary_block(summary: Summary | None) -> list[str]:
    if summary is None:
        return []
    return ["", f"> **[Généré]** {summary.text}", ""]


def _content_lines(
    nodes: Sequence[Node], depth: int, summaries_by_target: dict[str, Summary]
) -> list[str]:
    lines: list[str] = []
    heading = "#" * min(depth, _MAX_HEADING_DEPTH)
    for node in nodes:
        lines.append(f"{heading} {node.title}")
        lines.extend(_summary_block(summaries_by_target.get(node.id)))
        lines.extend(_content_lines(node.children, depth + 1, summaries_by_target))
    return lines


def export_markdown(
    book: Book,
    explicit: ExplicitMetadata,
    verified: VerifiedToc,
    tree: StructureTree,
    summaries: Sequence[Summary],
) -> str:
    summaries_by_target = {summary.target_id: summary for summary in summaries}
    lines = [
        *_metadata_section(book, explicit),
        *_toc_section(verified),
        "## Contenu",
        "",
        *_content_lines(tree.roots, 3, summaries_by_target),
    ]
    return "\n".join(lines).rstrip() + "\n"
