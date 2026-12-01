"""P5 page elements: footnotes, images, figures and tables (P5-13 to P5-17).

Listed per page under `PageText.elements` (P5-13). `TableElement` is also persisted on
its own as `05_extract/tables/p{NNNN}_{k}.json` (P5-16), hence `PersistedModel`; the
other kinds only ever appear inline, so a plain `CoreModel` is enough for them.

Importing this module resolves `PageText.elements`'s forward reference (see
`delonghi.core.models.extraction`): `models/__init__.py` must import `elements` for
`PageText` to be usable, which it does transitively through this import.
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import Field as PydanticField

from delonghi.core.models.base import CoreModel, PersistedModel
from delonghi.core.models.extraction import BoundingBox, PageText, TableCell


class FootnoteElement(CoreModel):
    """A footnote: its call marker, text, page and (when detectable) calling block (P5-14)."""

    kind: Literal["footnote"] = "footnote"
    id: str
    page: int = PydanticField(ge=1)
    call: str
    text: str
    block_id: str | None = None


class ImageElement(CoreModel):
    """An image or figure, extracted to its own PNG file (P5-15)."""

    kind: Literal["image", "figure"]
    id: str
    page: int = PydanticField(ge=1)
    rank: int = PydanticField(ge=1, description="k: rank on the page, from 1 (P5-15).")
    path: str
    caption: str | None = None
    bbox: BoundingBox
    width: int = PydanticField(ge=1)
    height: int = PydanticField(ge=1)


class TableElement(PersistedModel):
    """A table: structure (rows, columns, merged cells) and its other representations
    (P5-16): also written as `tables/p{NNNN}_{k}.json` (this model), `.md`, `.html`
    and `.png`.
    """

    kind: Literal["table"] = "table"
    id: str
    page: int = PydanticField(ge=1)
    rank: int = PydanticField(ge=1, description="k: rank on the page, from 1 (P5-16).")
    caption: str | None = None
    rows: int = PydanticField(ge=1)
    cols: int = PydanticField(ge=1)
    cells: list[TableCell]
    json_path: str
    markdown_path: str
    html_path: str
    image_path: str


Element = Annotated[
    FootnoteElement | ImageElement | TableElement, PydanticField(discriminator="kind")
]
"""An element of `PageText.elements` (P5-13 to P5-17)."""

PageText.model_rebuild(_types_namespace={"Element": Element})
