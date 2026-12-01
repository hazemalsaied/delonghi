"""Document structure tree (P7)."""

from __future__ import annotations

from pydantic import Field as PydanticField

from delonghi.core.models.base import CoreModel, PersistedModel, Slug
from delonghi.core.models.enums import NodeKind


class Node(CoreModel):
    """A node of the structure tree. Its id is `{slug}/n01/n03/...` (P7-04)."""

    id: str
    kind: NodeKind
    title: str
    level: int = PydanticField(ge=0)
    toc_entry_id: str | None = None
    page_start: int = PydanticField(ge=1)
    page_end: int = PydanticField(ge=1)
    char_start: int = PydanticField(ge=0)
    char_end: int = PydanticField(ge=0)
    tokens_own: int = PydanticField(ge=0)
    tokens_total: int = PydanticField(ge=0)
    summarizable: bool = True
    children: list[Node] = PydanticField(default_factory=list)


class StructureTree(PersistedModel):
    """`07_structure/tree.json`: the document's structure tree (P7-01)."""

    slug: Slug
    version: int = PydanticField(ge=1)
    roots: list[Node] = PydanticField(default_factory=list)
