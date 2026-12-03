"""Tests de l'étape P13 — export : formats activés, conformité `book.json` et
`chunks.jsonl` (round-trip Pydantic), Markdown (métadonnées, TDM, contenu, résumés en
citation étiquetée « généré »), mise à jour du livre et publication de l'événement de
fin d'ingestion (P13-01, P13-02, P13-03, P13-04, P13-08, EVT-01)."""

from __future__ import annotations

import re
from datetime import UTC, datetime

import pytest
from pydantic import JsonValue

from delonghi.core import paths
from delonghi.core.artifacts import write_json, write_jsonl
from delonghi.core.config import load_config
from delonghi.core.container import Ports, build_ports
from delonghi.core.errors import DocumentNotFoundError
from delonghi.core.models import (
    BlockType,
    Book,
    BoundingBox,
    Chunk,
    DoclingExtraction,
    ExtractedBlock,
    ExtractedPage,
    GeneratedBy,
    ImplicitEntity,
    ImplicitMetadata,
    ImplicitMetadataResult,
    NodeKind,
    RightsLevel,
    Summary,
    SummaryLevel,
    TocEntry,
    VerifiedToc,
)
from delonghi.core.models.metadata import ExplicitMetadata
from delonghi.core.models.provenance import Field, Provenance
from delonghi.core.models.structure import Node, StructureTree
from delonghi.core.steps.base import StepContext
from delonghi.core.steps.p13_export import ExportStep
from delonghi.core.steps.p13_export.json_export import export_json, export_jsonl
from delonghi.core.steps.p13_export.markdown_export import export_markdown
from tests.fakes import FakeEventPublisher, fake_registry

SLUG = "le-petit-prince-a71c0e94"
NOW = datetime(2026, 1, 1, tzinfo=UTC)


# --- construction helpers -------------------------------------------------------------------


def _book(**overrides: object) -> Book:
    data: dict[str, object] = {
        "slug": SLUG,
        "sha256": "a" * 64,
        "original_filename": "x.pdf",
        "owner_id": "u1",
        "main_language": "fra",
    }
    data.update(overrides)
    return Book(**data)  # type: ignore[arg-type]


def _field(value: JsonValue) -> Field:
    return Field(value=value, source="page:1", updated_at=NOW)


def _chunk(node_id: str, index: int) -> Chunk:
    return Chunk(
        id=f"{node_id}:{index:03d}:aaaaaaaaaaaa",
        slug=SLUG,
        version=1,
        node_id=node_id,
        node_path=["Chapitre"],
        page_start=1,
        page_end=1,
        char_start=0,
        char_end=10,
        tokens=5,
        language="fra",
        text="Du texte.",
        text_with_titles="Chapitre > Du texte.",
        text_hash="b" * 64,
        rights_level=RightsLevel.COPYRIGHTED,
    )


def _node(node_id: str, title: str, level: int, children: list[Node] | None = None) -> Node:
    return Node(
        id=node_id,
        kind=NodeKind.CHAPTER,
        title=title,
        level=level,
        page_start=1,
        page_end=1,
        char_start=0,
        char_end=10,
        tokens_own=5,
        tokens_total=5,
        children=children or [],
    )


def _summary(target_id: str, text: str) -> Summary:
    return Summary(
        id=f"sum-{target_id}",
        target_id=target_id,
        level=SummaryLevel.UNIT,
        language="fra",
        text=text,
        generated_by=GeneratedBy(provider="deepseek", model="deepseek-chat", prompt_version="v1"),
    )


def _setup(
    *, book: Book | None = None, formats: list[str] | None = None, version: int = 1
) -> tuple[StepContext, Ports]:
    registry = fake_registry()
    overrides: dict[str, object] = {}
    if formats is not None:
        overrides["export"] = {"formats": formats}
    config = load_config({"steps": overrides} if overrides else {})
    ports = build_ports(config, registry)
    if book is not None:
        ports.state_store.save_book(book)
    ctx = StepContext(
        slug=SLUG, version=version, step_id="P13", config=config, ports=ports, prompts=None
    )
    return ctx, ports


def _write_p12_chunks(ports: Ports, version: int, chunks: list[Chunk]) -> None:
    write_jsonl(ports.storage, paths.step_file(SLUG, version, "P12", "chunks.jsonl"), chunks)


def _write_p11_language(ports: Ports, version: int, lang: str) -> None:
    write_json(ports.storage, paths.step_file(SLUG, version, "P11", f"{lang}.json"), {"x": 1})


def _write_markdown_inputs(
    ports: Ports,
    version: int,
    *,
    explicit: ExplicitMetadata,
    verified: VerifiedToc,
    tree: StructureTree,
    summaries: list[Summary],
) -> None:
    write_json(ports.storage, paths.step_file(SLUG, version, "P3", "explicit.json"), explicit)
    write_json(ports.storage, paths.step_file(SLUG, version, "P6", "verified.json"), verified)
    write_json(ports.storage, paths.step_file(SLUG, version, "P7", "tree.json"), tree)
    from delonghi.core.models import SummaryResult

    write_json(
        ports.storage,
        paths.step_file(SLUG, version, "P9", "summaries.json"),
        SummaryResult(slug=SLUG, version=version, summaries=summaries),
    )


def _write_tei_inputs(
    ports: Ports,
    version: int,
    *,
    explicit: ExplicitMetadata,
    tree: StructureTree,
    summaries: list[Summary],
    keywords: list[str],
) -> None:
    from delonghi.core.models import SummaryResult

    write_json(ports.storage, paths.step_file(SLUG, version, "P3", "explicit.json"), explicit)
    write_json(ports.storage, paths.step_file(SLUG, version, "P7", "tree.json"), tree)
    bbox = BoundingBox(left=0, top=0, right=1, bottom=1)
    pages = [
        ExtractedPage(
            index=1,
            blocks=[ExtractedBlock(type=BlockType.PARAGRAPH, text="Du texte.", page=1, bbox=bbox)],
            engine="text_layer",
            confidence=1.0,
        )
    ]
    write_json(
        ports.storage,
        paths.step_file(SLUG, version, "P5", "docling.json"),
        DoclingExtraction(slug=SLUG, version=version, pages=pages),
    )
    write_json(
        ports.storage,
        paths.step_file(SLUG, version, "P9", "summaries.json"),
        SummaryResult(slug=SLUG, version=version, summaries=summaries),
    )
    write_json(
        ports.storage,
        paths.step_file(SLUG, version, "P10", "implicit.json"),
        ImplicitMetadataResult(
            slug=SLUG,
            version=version,
            metadata=ImplicitMetadata(
                keywords=[
                    ImplicitEntity(
                        name=kw,
                        source=Provenance.GENERATED,
                        generated_by=GeneratedBy(
                            provider="deepseek", model="deepseek-chat", prompt_version="v1"
                        ),
                    )
                    for kw in keywords
                ]
            ),
        ),
    )


# --- P13-01 : seuls les formats activés sont produits --------------------------------------


def test_only_activated_formats_are_produced_as_artifacts() -> None:
    """Vérifie P13-01 : seul le format `json` listé dans la configuration est produit ;
    `jsonl` et `markdown`, absents de la liste, ne le sont pas."""
    book = _book()
    ctx, ports = _setup(book=book, formats=["json"])

    result = ExportStep().run(ctx)

    assert result.artifacts == [ctx.artifact("book.json")]
    assert not ports.storage.exists(ctx.artifact("chunks.jsonl"))
    assert not ports.storage.exists(ctx.artifact("book.md"))


def test_tei_format_produces_a_valid_tei_artifact() -> None:
    """Vérifie P13-01 et P13-05 : `tei` dans la configuration produit `book.tei.xml`,
    qui valide contre `schemas/tei/delonghi.rng`."""
    from delonghi.core.steps.p13_export.tei_export import validate_tei

    book = _book()
    ctx, ports = _setup(book=book, formats=["json", "tei"])
    _write_tei_inputs(
        ports,
        1,
        explicit=ExplicitMetadata(slug=SLUG, version=1),
        tree=StructureTree(slug=SLUG, version=1, roots=[_node("a", "Chapitre Un", 1)]),
        summaries=[_summary("a", "Resume.")],
        keywords=["kw1"],
    )

    result = ExportStep().run(ctx)

    assert ctx.artifact("book.tei.xml") in result.artifacts
    xml_bytes = ports.storage.read(ctx.artifact("book.tei.xml"))
    assert validate_tei(xml_bytes) == []


def test_invalid_tei_raises_tei_invalid_error_and_writes_no_artifact(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Vérifie P13-05 : si le TEI produit ne valide pas contre le schéma, l'étape lève
    `TeiInvalidError` plutôt que d'écrire un document invalide."""
    from delonghi.core.errors import TeiInvalidError
    from delonghi.core.steps.p13_export import step as step_module

    monkeypatch.setattr(step_module, "validate_tei", lambda xml_bytes: ["not valid"])

    book = _book()
    ctx, ports = _setup(book=book, formats=["tei"])
    _write_tei_inputs(
        ports,
        1,
        explicit=ExplicitMetadata(slug=SLUG, version=1),
        tree=StructureTree(slug=SLUG, version=1, roots=[_node("a", "Chapitre Un", 1)]),
        summaries=[_summary("a", "Resume.")],
        keywords=["kw1"],
    )

    with pytest.raises(TeiInvalidError):
        ExportStep().run(ctx)

    assert not ports.storage.exists(ctx.artifact("book.tei.xml"))


def test_artifacts_are_ordered_jsonl_then_json_then_markdown() -> None:
    """Vérifie P13-01 : lorsque plusieurs formats sont activés, `StepResult.artifacts`
    les liste dans l'ordre jsonl, json, markdown."""
    book = _book()
    ctx, ports = _setup(book=book, formats=["markdown", "json", "jsonl"])
    _write_p12_chunks(ports, 1, [_chunk("a", 0)])
    root = _node("a", "Chapitre Un", 1)
    _write_markdown_inputs(
        ports,
        1,
        explicit=ExplicitMetadata(slug=SLUG, version=1),
        verified=VerifiedToc(entries=[]),
        tree=StructureTree(slug=SLUG, version=1, roots=[root]),
        summaries=[],
    )

    result = ExportStep().run(ctx)

    assert result.artifacts == [
        ctx.artifact("chunks.jsonl"),
        ctx.artifact("book.json"),
        ctx.artifact("book.md"),
    ]


def test_missing_book_raises_document_not_found_error() -> None:
    """Vérifie le contrat de l'étape : si le livre n'existe pas dans le `StateStore`,
    l'étape lève `DocumentNotFoundError`."""
    ctx, _ = _setup(book=None, formats=["json"])

    with pytest.raises(DocumentNotFoundError):
        ExportStep().run(ctx)


# --- P13-02 : export JSON conforme à book.schema.json (round-trip) --------------------------


def test_export_json_round_trips_through_the_book_schema() -> None:
    """Vérifie P13-02 : l'export `json` contient le document complet ; relu avec
    `Book.model_validate_json`, il redonne un `Book` identique (conformité au schéma
    `book.schema.json`, qui est `Book.model_json_schema()`)."""
    book = _book(main_language="ara", rights_level=RightsLevel.PUBLIC_DOMAIN)
    registry = fake_registry()
    ports = build_ports(load_config(), registry)
    path = "runs/x/book.json"

    export_json(ports.storage, path, book)

    raw = ports.storage.read(path).decode()
    reloaded = Book.model_validate_json(raw)
    assert reloaded == book


def test_json_export_is_also_written_to_the_canonical_document_level_path() -> None:
    """Vérifie P13-02 : en plus de `13_export/book.json`, le contenu est copié vers le
    chemin canonique `runs/{slug}/book.json`, au niveau du document, avec un contenu
    identique."""
    book = _book()
    ctx, ports = _setup(book=book, formats=["json"])

    ExportStep().run(ctx)

    versioned_path = ctx.artifact("book.json")
    canonical_path = paths.book_json(SLUG)
    assert ports.storage.exists(canonical_path)
    assert ports.storage.read(canonical_path) == ports.storage.read(versioned_path)


# --- P13-03 : export JSONL conforme à chunk.schema.json (round-trip) ------------------------


def test_export_jsonl_round_trips_through_the_chunk_schema_and_returns_the_count() -> None:
    """Vérifie P13-03 : l'export `jsonl` contient un chunk par ligne ; chaque ligne
    relue avec `Chunk.model_validate_json` redonne un `Chunk` identique (conformité au
    schéma `chunk.schema.json`) ; le nombre de chunks est retourné."""
    chunks = [_chunk("a", 0), _chunk("a", 1)]
    registry = fake_registry()
    ports = build_ports(load_config(), registry)
    chunks_path = "runs/x/v1/12_chunks/chunks.jsonl"
    export_path = "runs/x/v1/13_export/chunks.jsonl"
    write_jsonl(ports.storage, chunks_path, chunks)

    count = export_jsonl(ports.storage, chunks_path, export_path)

    assert count == 2
    raw_lines = [line for line in ports.storage.read(export_path).decode().splitlines() if line]
    assert len(raw_lines) == 2
    reloaded = [Chunk.model_validate_json(line) for line in raw_lines]
    assert reloaded == chunks


def test_export_jsonl_updates_the_books_chunks_uri_to_the_export_path() -> None:
    """Vérifie P13-03 : lorsque `jsonl` est activé, `Book.chunks_uri` est mis à jour
    vers le nouveau chemin d'export (`13_export/chunks.jsonl`), pas celui de P12."""
    book = _book()
    ctx, ports = _setup(book=book, formats=["jsonl"])
    _write_p12_chunks(ports, 1, [_chunk("a", 0)])

    ExportStep().run(ctx)

    saved = ports.state_store.get_book(SLUG)
    assert saved is not None
    assert saved.chunks_uri == ctx.artifact("chunks.jsonl")
    p12_path = paths.step_file(SLUG, 1, "P12", "chunks.jsonl")
    assert saved.chunks_uri != p12_path


# --- P13-04 : export Markdown -----------------------------------------------------------------


def _build_markdown_scene() -> tuple[
    Book, ExplicitMetadata, VerifiedToc, StructureTree, list[Summary]
]:
    book = _book(main_language="fra")
    explicit = ExplicitMetadata(
        slug=SLUG,
        version=1,
        fields={
            "title": _field("Le Petit Prince"),
            "authors": _field(["Antoine de Saint-Exupéry"]),
        },
    )
    verified = VerifiedToc(
        entries=[
            TocEntry(id="t1", title="Partie I", level=1, source=Provenance.EXTRACTED),
            TocEntry(id="t2", title="Chapitre Un", level=2, source=Provenance.EXTRACTED),
        ]
    )
    leaf = _node("a", "Chapitre Un", 2)
    root = _node("part1", "Partie I", 1, children=[leaf])
    tree = StructureTree(slug=SLUG, version=1, roots=[root])
    summaries = [_summary("a", "Un résumé du chapitre un.")]
    return book, explicit, verified, tree, summaries


def test_markdown_metadata_header_uses_explicit_fields_and_book_defaults() -> None:
    """Vérifie P13-04 : l'export Markdown ouvre par le titre et les métadonnées
    (auteurs, langue, droits) lues depuis les métadonnées explicites et le livre."""
    book, explicit, verified, tree, summaries = _build_markdown_scene()

    text = export_markdown(book, explicit, verified, tree, summaries)

    assert text.startswith("# Le Petit Prince")
    assert "- **Auteurs** : Antoine de Saint-Exupéry" in text
    assert "- **Langue** : fra" in text
    assert "- **Droits** : copyrighted" in text


def test_markdown_metadata_falls_back_to_slug_and_placeholders_when_fields_are_missing() -> None:
    """Vérifie P13-04 : à défaut de titre explicite, le titre replie sur `book.slug` ;
    à défaut d'auteurs, le texte affiché est `?` ; à défaut de langue, `und`."""
    book = _book(main_language=None)
    explicit = ExplicitMetadata(slug=SLUG, version=1, fields={})
    verified = VerifiedToc(entries=[])
    tree = StructureTree(slug=SLUG, version=1, roots=[])

    text = export_markdown(book, explicit, verified, tree, [])

    assert text.startswith(f"# {SLUG}")
    assert "- **Auteurs** : ?" in text
    assert "- **Langue** : und" in text


def test_markdown_toc_section_lists_entries_indented_by_level() -> None:
    """Vérifie P13-04 : la section table des matières liste une entrée par `TocEntry`
    de la TDM vérifiée, indentée de `2 * (level - 1)` espaces."""
    book, explicit, verified, tree, summaries = _build_markdown_scene()

    text = export_markdown(book, explicit, verified, tree, summaries)

    assert "## Table des matières" in text
    assert "- Partie I" in text
    assert "  - Chapitre Un" in text


def test_markdown_content_section_follows_structure_with_increasing_heading_depth() -> None:
    """Vérifie P13-04 : la section contenu reproduit l'arbre de structure en
    profondeur, avec un titre Markdown dont la profondeur de `#` augmente du nœud
    racine vers ses enfants."""
    book, explicit, verified, tree, summaries = _build_markdown_scene()

    text = export_markdown(book, explicit, verified, tree, summaries)

    assert "## Contenu" in text
    headings = {
        m.group(2): len(m.group(1))
        for m in re.finditer(r"^(#+) (Partie I|Chapitre Un)$", text, re.MULTILINE)
    }
    assert headings["Chapitre Un"] == headings["Partie I"] + 1


def test_markdown_summary_appears_as_a_labelled_generated_blockquote_after_its_node() -> None:
    """Vérifie P13-04 : un nœud ayant un résumé correspondant (`target_id == node.id`)
    est immédiatement suivi d'un bloc de citation étiqueté `[Généré]` portant le texte
    du résumé ; un nœud sans résumé n'a aucun bloc de citation."""
    book, explicit, verified, tree, summaries = _build_markdown_scene()

    text = export_markdown(book, explicit, verified, tree, summaries)

    assert "> **[Généré]** Un résumé du chapitre un." in text
    chapitre_idx = text.index("Chapitre Un")
    quote_idx = text.index("> **[Généré]**")
    assert quote_idx > chapitre_idx
    # "Partie I" has no matching summary (only "a" does): no quote block right after it.
    partie_heading_idx = re.search(r"^#+ Partie I$", text, re.MULTILINE).start()  # type: ignore[union-attr]
    next_lines = text[partie_heading_idx:].splitlines()[1:3]
    assert not any("[Généré]" in line for line in next_lines)


def test_export_markdown_is_written_when_markdown_format_is_activated() -> None:
    """Vérifie P13-04 : lorsque `markdown` est activé dans la configuration, l'étape
    écrit l'export à `13_export/book.md`."""
    book, explicit, verified, tree, summaries = _build_markdown_scene()
    ctx, ports = _setup(book=book, formats=["markdown"])
    _write_markdown_inputs(
        ports, 1, explicit=explicit, verified=verified, tree=tree, summaries=summaries
    )

    ExportStep().run(ctx)

    assert ports.storage.exists(ctx.artifact("book.md"))
    content = ports.storage.read(ctx.artifact("book.md")).decode()
    assert content == export_markdown(book, explicit, verified, tree, summaries)


# --- P13-08, EVT-01 : événement de fin d'ingestion ------------------------------------------


def test_step_publishes_book_ingested_with_languages_at_first_version() -> None:
    """Vérifie P13-08, EVT-01 : à la version 1, l'étape publie `book.ingested` avec
    `book_uri` canonique, `chunks_uri` et l'union triée des langues (langue principale
    du livre + langues effectivement traduites, découvertes dans les artefacts P11)."""
    book = _book(main_language="fra")
    ctx, ports = _setup(book=book, formats=["json"], version=1)
    _write_p11_language(ports, 1, "eng")
    _write_p11_language(ports, 1, "ara")

    ExportStep().run(ctx)

    publisher = ports.event_publisher
    assert isinstance(publisher, FakeEventPublisher)
    [event] = publisher.events
    assert event.event == "book.ingested"
    assert event.payload["book_uri"] == paths.book_json(SLUG)
    assert event.payload["languages"] == ["ara", "eng", "fra"]


def test_step_publishes_book_updated_with_changed_at_later_version() -> None:
    """Vérifie P13-08, EVT-01 : à partir de la version 2, l'étape publie `book.updated`
    avec `changed[]` repris de `book.validation.changed`, sans `languages`."""
    from delonghi.core.models.book import Validation

    book = _book(validation=Validation(changed=["toc", "summaries"]))
    ctx, ports = _setup(book=book, formats=["json"], version=2)

    ExportStep().run(ctx)

    publisher = ports.event_publisher
    assert isinstance(publisher, FakeEventPublisher)
    [event] = publisher.events
    assert event.event == "book.updated"
    assert event.payload["changed"] == ["toc", "summaries"]
    assert "languages" not in event.payload


def test_book_languages_field_is_updated_with_the_computed_language_set() -> None:
    """Vérifie P13-08 : `Book.languages`, persisté par l'étape, est mis à jour avec
    l'union triée calculée pour l'événement avant la sauvegarde."""
    book = _book(main_language="fra", languages=[])
    ctx, ports = _setup(book=book, formats=["json"], version=1)
    _write_p11_language(ports, 1, "eng")

    ExportStep().run(ctx)

    saved = ports.state_store.get_book(SLUG)
    assert saved is not None
    assert saved.languages == ["eng", "fra"]


def test_event_uses_the_updated_chunks_uri_when_jsonl_is_activated() -> None:
    """Vérifie P13-08 : lorsque `jsonl` est activé, l'événement publié porte le
    `chunks_uri` final, mis à jour vers le chemin d'export, pas celui de P12."""
    book = _book()
    ctx, ports = _setup(book=book, formats=["jsonl"], version=1)
    _write_p12_chunks(ports, 1, [_chunk("a", 0)])

    ExportStep().run(ctx)

    publisher = ports.event_publisher
    assert isinstance(publisher, FakeEventPublisher)
    [event] = publisher.events
    assert event.payload["chunks_uri"] == ctx.artifact("chunks.jsonl")


# --- Contrat de l'étape (STEP-01) ------------------------------------------------------------


def test_step_identity_and_dependencies() -> None:
    """Vérifie le contrat STEP-01 de l'étape : identifiant `P13`, dépendances `P3`,
    `P5`, `P6`, `P7`, `P9`, `P10`, `P11`, `P12` (T-037 ajoute `P5`/`P10` pour le TEI)."""
    assert ExportStep.id == "P13"
    assert ExportStep.depends_on == ("P3", "P5", "P6", "P7", "P9", "P10", "P11", "P12")
