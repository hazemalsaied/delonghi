"""Tests de l'étape P5 — notes, images, tableaux et figures (P5-13 à P5-17).

Interfaces attendues, non encore implémentées au moment de l'écriture de ces tests :

- `delonghi.core.models.elements` : `FootnoteElement`, `ImageElement`, `TableElement`,
  `TableCell`, `Element` (union discriminée sur `kind`).
- `delonghi.core.models.extraction.ExtractedBlock` étendu avec :
  - `id: str | None = None` — identifiant du bloc, posé par l'extracteur quand il est
    connu ; sert à retrouver le bloc qui contient l'appel d'une note (P5-14).
  - `table_rows: int | None`, `table_cols: int | None`, `table_cells: list[TableCell] | None`
    — structure du tableau (lignes, colonnes, cellules avec fusion), pour un bloc `table`.
- `delonghi.core.models.extraction.PageText.elements: list[Element]` — éléments de la page
  (P5-13).

Convention d'appel de note retenue pour ces tests (non fixée par la spec, à documenter dans
le code) : le texte d'un bloc `footnote` commence par son appel suivi de « . » puis du texte
de la note (`"1. Texte de la note."`), conforme aux fixtures déjà utilisées par le test P5-03.
Le bloc contenant l'appel est identifié par simple présence de l'appel dans son texte ; il
n'est « détectable » (P5-14) que si ce bloc porte un `id`.
"""

from __future__ import annotations

from typing import Any

import pytest

from delonghi.core import paths
from delonghi.core.artifacts import read_json, read_jsonl
from delonghi.core.config import load_config
from delonghi.core.container import Ports, build_ports
from delonghi.core.models import (
    BoundingBox,
    ExtractedBlock,
    ExtractedPage,
    FootnoteElement,
    ImageElement,
    PageText,
    TableCell,
    TableElement,
)
from delonghi.core.steps.base import StepContext
from delonghi.core.steps.p5_extract import ExtractStep
from tests.fakes import FakeExtractor, FakeImageProcessor, FakePdf, FakePdfReader, fake_registry

SLUG = "le-petit-prince-a71c0e94"
BODY_BOX = BoundingBox(left=0.1, top=0.3, right=0.9, bottom=0.6)
CAPTION_BOX = BoundingBox(left=0.1, top=0.6, right=0.9, bottom=0.65)


def _block(
    text: str,
    bbox: BoundingBox = BODY_BOX,
    *,
    page: int = 1,
    type: str = "paragraph",
    level: int | None = None,
    id: str | None = None,
    table_rows: int | None = None,
    table_cols: int | None = None,
    table_cells: list[TableCell] | None = None,
) -> ExtractedBlock:
    return ExtractedBlock.model_validate(
        {
            "type": type,
            "level": level,
            "text": text,
            "page": page,
            "bbox": bbox,
            "id": id,
            "table_rows": table_rows,
            "table_cols": table_cols,
            "table_cells": table_cells,
        }
    )


def _page(index: int, blocks: list[ExtractedBlock]) -> ExtractedPage:
    return ExtractedPage(index=index, blocks=blocks, engine="text_layer", confidence=1.0)


def _setup(
    pages: list[ExtractedPage],
    *,
    config_layer: dict[str, Any] | None = None,
    image_size: tuple[int, int] = (120, 80),
) -> tuple[StepContext, Ports, FakePdfReader, FakeImageProcessor]:
    extractor = FakeExtractor(pages)
    pdf_reader = FakePdfReader(FakePdf())
    image_processor = FakeImageProcessor(size=image_size)
    registry = fake_registry()
    registry.register("extractor", "docling", lambda ctx: extractor)
    registry.register("pdf_reader", "pypdfium2", lambda ctx: pdf_reader)
    registry.register("image_processor", "pillow", lambda ctx: image_processor)
    config = load_config(config_layer or {})
    ports = build_ports(config, registry)
    ports.storage.write(paths.source_pdf(SLUG), b"%PDF-1.7 fake content")
    ctx = StepContext(slug=SLUG, version=1, step_id="P5", config=config, ports=ports, prompts=None)
    return ctx, ports, pdf_reader, image_processor


def _pages_jsonl(ports: Ports) -> list[PageText]:
    path = paths.step_file(SLUG, 1, "P5", "pages.jsonl")
    return read_jsonl(ports.storage, path, PageText)


def _image_path(page: int, k: int) -> str:
    return paths.step_file(SLUG, 1, "P5", f"images/{paths.page_name(page, 'png', k=k)}")


def _table_path(page: int, k: int, extension: str) -> str:
    return paths.step_file(SLUG, 1, "P5", f"tables/{paths.page_name(page, extension, k=k)}")


# --- P5-13 : elements[] par page -------------------------------------------------------------------


def test_elements_list_contains_every_kind_present_on_the_page() -> None:
    """Vérifie P5-13 : `elements[]` liste note, image, tableau et figure présents sur la page."""
    page = _page(
        1,
        [
            _block("Corps de la page.", BODY_BOX, page=1),
            _block("1. Une note de bas de page.", page=1, type="footnote"),
            _block("", page=1, type="image"),
            _block("", page=1, type="figure"),
            _block(
                "A;B",
                page=1,
                type="table",
                table_rows=1,
                table_cols=2,
                table_cells=[
                    TableCell(row=0, col=0, text="A"),
                    TableCell(row=0, col=1, text="B"),
                ],
            ),
        ],
    )
    ctx, ports, _pdf, _img = _setup([page])

    ExtractStep().run(ctx)

    [entry] = _pages_jsonl(ports)
    kinds = sorted(element.kind for element in entry.elements)
    assert kinds == ["figure", "footnote", "image", "table"]


def test_elements_list_is_empty_without_notes_images_tables_or_figures() -> None:
    """Vérifie P5-13 : sans note, image, tableau ni figure, `elements[]` est vide."""
    page = _page(1, [_block("Un simple paragraphe.", BODY_BOX, page=1)])
    ctx, ports, _pdf, _img = _setup([page])

    ExtractStep().run(ctx)

    [entry] = _pages_jsonl(ports)
    assert entry.elements == []


@pytest.mark.parametrize(
    ("excluded", "block_type"),
    [("footnotes", "footnote"), ("images", "image"), ("tables", "table"), ("figures", "figure")],
)
def test_keep_configuration_excludes_the_matching_kind(excluded: str, block_type: str) -> None:
    """Vérifie P5-13 : `steps.extract.keep` sans un type retire ce type de `elements[]`."""
    kept = [k for k in ("footnotes", "images", "tables", "figures") if k != excluded]
    blocks = [
        _block("1. Une note.", page=1, type="footnote"),
        _block("", page=1, type="image"),
        _block("", page=1, type="figure"),
        _block(
            "A",
            page=1,
            type="table",
            table_rows=1,
            table_cols=1,
            table_cells=[TableCell(row=0, col=0, text="A")],
        ),
    ]
    page = _page(1, blocks)
    ctx, ports, _pdf, _img = _setup([page], config_layer={"steps": {"extract": {"keep": kept}}})

    ExtractStep().run(ctx)

    [entry] = _pages_jsonl(ports)
    kinds = {element.kind for element in entry.elements}
    assert block_type not in kinds
    assert len(kinds) == 3


# --- P5-14 : notes de bas de page -------------------------------------------------------------------


def test_footnote_element_keeps_its_call_text_and_page() -> None:
    """Vérifie P5-14 : la note conserve son appel, son texte et sa page."""
    page = _page(2, [_block("3. Troisième note de bas de page.", page=2, type="footnote")])
    ctx, ports, _pdf, _img = _setup([page])

    ExtractStep().run(ctx)

    [entry] = _pages_jsonl(ports)
    [note] = [e for e in entry.elements if isinstance(e, FootnoteElement)]
    assert (note.call, note.text, note.page) == ("3", "Troisième note de bas de page.", 2)


def test_footnote_block_id_is_set_when_its_call_is_found_in_an_identified_block() -> None:
    """Vérifie P5-14 : l'identifiant du bloc d'appel est conservé quand il est détectable."""
    page = _page(
        1,
        [
            _block("Il cita un mot1 important.", page=1, type="paragraph", id="b-paragraph-1"),
            _block("1. Note associée au mot.", page=1, type="footnote"),
        ],
    )
    ctx, ports, _pdf, _img = _setup([page])

    ExtractStep().run(ctx)

    [entry] = _pages_jsonl(ports)
    [note] = [e for e in entry.elements if isinstance(e, FootnoteElement)]
    assert note.block_id == "b-paragraph-1"


def test_footnote_block_id_is_none_when_the_call_cannot_be_located() -> None:
    """Vérifie P5-14 : sans bloc d'appel repérable, `block_id` vaut `None`."""
    page = _page(
        1,
        [
            _block("Aucun appel ici.", page=1, type="paragraph", id="b-paragraph-1"),
            _block("1. Note orpheline.", page=1, type="footnote"),
        ],
    )
    ctx, ports, _pdf, _img = _setup([page])

    ExtractStep().run(ctx)

    [entry] = _pages_jsonl(ports)
    [note] = [e for e in entry.elements if isinstance(e, FootnoteElement)]
    assert note.block_id is None


# --- P5-15 : images et figures -----------------------------------------------------------------------


def test_image_is_written_as_png_with_caption_bbox_and_dimensions() -> None:
    """Vérifie P5-15 : l'image est extraite en PNG avec sa légende, sa boîte et ses dimensions."""
    page = _page(
        1,
        [
            _block("", BODY_BOX, page=1, type="image"),
            _block("Légende de l'image", CAPTION_BOX, page=1, type="caption"),
        ],
    )
    ctx, ports, _pdf, image_processor = _setup([page], image_size=(321, 654))

    ExtractStep().run(ctx)

    path = _image_path(1, 1)
    assert ports.storage.exists(path)
    assert ports.storage.read(path).startswith(b"\x89PNG")
    [entry] = _pages_jsonl(ports)
    [image] = [e for e in entry.elements if isinstance(e, ImageElement)]
    assert image.path == path
    assert image.caption == "Légende de l'image"
    assert image.bbox == BODY_BOX
    assert (image.width, image.height) == (321, 654)
    assert ("crop", (BODY_BOX.left, BODY_BOX.top, BODY_BOX.right, BODY_BOX.bottom)) in (
        image_processor.operations
    )


def test_figure_without_a_caption_block_has_no_caption() -> None:
    """Vérifie P5-15 : une figure sans légende détectée a `caption` à `None`."""
    page = _page(1, [_block("", BODY_BOX, page=1, type="figure")])
    ctx, ports, _pdf, _img = _setup([page])

    ExtractStep().run(ctx)

    assert ports.storage.exists(_image_path(1, 1))
    [entry] = _pages_jsonl(ports)
    [figure] = [e for e in entry.elements if isinstance(e, ImageElement)]
    assert figure.kind == "figure"
    assert figure.caption is None


def test_image_and_figure_ranks_increment_together_from_one_on_the_same_page() -> None:
    """Vérifie P5-15 : `k` commence à 1 et s'incrémente sur la page pour images et figures."""
    page = _page(
        1,
        [
            _block("", BODY_BOX, page=1, type="image"),
            _block("", BODY_BOX, page=1, type="figure"),
        ],
    )
    ctx, ports, _pdf, _img = _setup([page])

    ExtractStep().run(ctx)

    assert ports.storage.exists(_image_path(1, 1))
    assert ports.storage.exists(_image_path(1, 2))
    [entry] = _pages_jsonl(ports)
    ranks = sorted(e.rank for e in entry.elements if isinstance(e, ImageElement))
    assert ranks == [1, 2]


def test_image_rank_restarts_at_one_on_the_next_page() -> None:
    """Vérifie P5-15 : le rang `k` repart de 1 sur chaque nouvelle page."""
    pages = [
        _page(1, [_block("", BODY_BOX, page=1, type="image")]),
        _page(2, [_block("", BODY_BOX, page=2, type="image")]),
    ]
    ctx, ports, _pdf, _img = _setup(pages)

    ExtractStep().run(ctx)

    assert ports.storage.exists(_image_path(1, 1))
    assert ports.storage.exists(_image_path(2, 1))


# --- P5-16 : tableaux ---------------------------------------------------------------------------------


def _merged_table_block(page: int = 1, *, caption: bool = True) -> list[ExtractedBlock]:
    cells = [
        TableCell(row=0, col=0, row_span=2, col_span=1, text="En-tete fusionnee"),
        TableCell(row=0, col=1, row_span=1, col_span=1, text="B1"),
        TableCell(row=1, col=1, row_span=1, col_span=1, text="B2"),
    ]
    blocks = [
        _block(
            "En-tete fusionnee;B1;B2",
            BODY_BOX,
            page=page,
            type="table",
            table_rows=2,
            table_cols=2,
            table_cells=cells,
        )
    ]
    if caption:
        blocks.append(_block("Legende du tableau", CAPTION_BOX, page=page, type="caption"))
    return blocks


def test_table_is_written_as_structured_json_markdown_html_and_png() -> None:
    """Vérifie P5-16 : le tableau est conservé en JSON structuré, Markdown, HTML et PNG."""
    page = _page(1, _merged_table_block())
    ctx, ports, _pdf, _img = _setup([page])

    ExtractStep().run(ctx)

    json_path = _table_path(1, 1, "json")
    markdown_path = _table_path(1, 1, "md")
    html_path = _table_path(1, 1, "html")
    png_path = _table_path(1, 1, "png")
    for path in (json_path, markdown_path, html_path, png_path):
        assert ports.storage.exists(path)

    data = read_json(ports.storage, json_path)
    assert (data["rows"], data["cols"]) == (2, 2)
    merged = next(c for c in data["cells"] if c["row"] == 0 and c["col"] == 0)
    assert (merged["row_span"], merged["col_span"]) == (2, 1)

    assert "En-tete fusionnee" in ports.storage.read(markdown_path).decode()
    assert "En-tete fusionnee" in ports.storage.read(html_path).decode()
    assert ports.storage.read(png_path).startswith(b"\x89PNG")


def test_table_element_keeps_its_caption_and_cells() -> None:
    """Vérifie P5-16 : le tableau référencé dans `elements[]` conserve sa légende et ses cellules."""
    page = _page(1, _merged_table_block())
    ctx, ports, _pdf, _img = _setup([page])

    ExtractStep().run(ctx)

    [entry] = _pages_jsonl(ports)
    [table] = [e for e in entry.elements if isinstance(e, TableElement)]
    assert table.caption == "Legende du tableau"
    merged = next(c for c in table.cells if c.row == 0 and c.col == 0)
    assert (merged.row_span, merged.col_span) == (2, 1)


def test_table_without_a_caption_block_has_no_caption() -> None:
    """Vérifie P5-16 : un tableau sans légende détectée a `caption` à `None`."""
    page = _page(1, _merged_table_block(caption=False))
    ctx, ports, _pdf, _img = _setup([page])

    ExtractStep().run(ctx)

    [entry] = _pages_jsonl(ports)
    [table] = [e for e in entry.elements if isinstance(e, TableElement)]
    assert table.caption is None


# --- P5-17 : identifiants référençables ----------------------------------------------------------------


def test_every_element_has_a_unique_id_across_the_document() -> None:
    """Vérifie P5-17 : chaque élément porte un identifiant unique, utilisable comme référence
    par la structure (P7) et les exports (P13)."""
    pages = [
        _page(
            1,
            [
                _block("1. Première note.", page=1, type="footnote"),
                _block("", page=1, type="image"),
            ],
        ),
        _page(
            2,
            [
                _block("2. Seconde note.", page=2, type="footnote"),
                _block("", page=2, type="figure"),
            ],
        ),
    ]
    ctx, ports, _pdf, _img = _setup(pages)

    ExtractStep().run(ctx)

    ids = [element.id for entry in _pages_jsonl(ports) for element in entry.elements]
    assert len(ids) == 4
    assert len(set(ids)) == len(ids)
    assert all(isinstance(i, str) and i for i in ids)
