"""`PATCH /books/{slug}/metadata` — editing a document's metadata by hand (§12).

The provenance `manual` is recorded by the route, never accepted from the client
(P3-07, P10-05). A caller able to send `source: "xmp"` could pass a hand-typed value
off as an extracted one, and GEN-15 would then protect the wrong thing: it is precisely
because the route sets `manual` itself that a later automatic run cannot overwrite the
correction.

Correcting a metadata value runs no step and does not move the document (ARCH-06): a
title is not an analysis. `PATCH /books/{slug}/document-kind`, which *does* invalidate
part of the analysis, belongs to T-058 with the other review edits.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, JsonValue

from delonghi.api.auth import get_deps
from delonghi.api.permissions import require_role
from delonghi.api.routes.books import owned_book
from delonghi.core.models import Book, Field, User
from delonghi.core.models.enums import Role
from delonghi.core.models.provenance import Provenance, merge_field
from delonghi.core.models.thematic import ImplicitEntity, ImplicitMetadata

router = APIRouter(tags=["metadata"])

MANUAL = "manual"
"""`Field.source` of a hand-edited value (P3-07)."""


class MetadataPatch(BaseModel):
    """Bare values, not `Field`s: the provenance is the route's to set, not the client's.

    An explicit field set to `null` is deleted. An implicit category absent from the
    body is left untouched; an empty list empties it (P10-05).
    """

    explicit: dict[str, JsonValue] | None = None
    implicit: dict[str, list[str]] | None = None


def _patch_explicit(book: Book, patch: dict[str, JsonValue], now: Any) -> dict[str, Field]:
    fields = dict(book.metadata_explicit)
    for name, value in patch.items():
        if value is None:
            fields.pop(name, None)
            continue
        incoming = Field(value=value, source=MANUAL, updated_at=now)
        # `merge_field` is the single place GEN-15 lives; a manual value always wins
        # here, but going through it keeps one rule in one place.
        fields[name] = merge_field(fields.get(name), incoming)
    return fields


def _patch_implicit(book: Book, patch: dict[str, list[str]]) -> ImplicitMetadata:
    current = book.metadata_implicit or ImplicitMetadata()
    update: dict[str, list[ImplicitEntity]] = {}
    for category, names in patch.items():
        if category not in ImplicitMetadata.model_fields:
            continue
        update[category] = [ImplicitEntity(name=name, source=Provenance.MANUAL) for name in names]
    return current.model_copy(update=update)


@router.patch("/books/{slug}/metadata")
def patch_metadata(
    slug: str,
    patch: MetadataPatch,
    user: User = Depends(require_role(Role.TESTER)),
    deps: Any = Depends(get_deps),
) -> Book:
    """P3-07, P10-05, GEN-15: edit explicit and implicit metadata by hand.

    Correcting a metadata value runs no step and does not move the document (ARCH-06):
    a title is not an analysis.
    """
    book = owned_book(deps, slug, user)
    update: dict[str, object] = {}
    if patch.explicit is not None:
        update["metadata_explicit"] = _patch_explicit(book, patch.explicit, deps.clock.now())
    if patch.implicit is not None:
        update["metadata_implicit"] = _patch_implicit(book, patch.implicit)
    if update:
        book = book.model_copy(update=update)
        deps.state_store.save_book(book)
    return book
