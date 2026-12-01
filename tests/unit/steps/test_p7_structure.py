"""Tests de l'étape P7 — structure du document : arbre de nœuds, bornes de contenu,
types, identifiants stables, comptage de tokens, `front_matter`, nœuds non résumables et
cas `article` (P7-01 à P7-08).

Convention retenue pour ces tests, afin de pouvoir prédire des positions de caractères
exactes (la spec ne fixe pas la règle de concatenation) : le texte intégral du document
est la concatenation, dans l'ordre de lecture (pages croissantes, blocs dans leur ordre
de page), du champ `text` de chaque bloc de `docling.json`, les blocs étant séparés par
un simple `"\\n"`. Cette convention n'est pas normative : si l'implémentation choisit une
autre règle de jointure, seules les valeurs numériques exactes de `char_start`/`char_end`
ci-dessous devront être ajustées ; les propriétés qualitatives (continuité des bornes,
ordre, bornes de page) resteraient, elles, valables.

Ces tests décrivent le comportement attendu de `StructureStep`
(`delonghi.core.steps.p7_structure`), module qui n'existe pas encore : ils doivent
échouer à l'import tant qu'il n'est pas écrit.
"""

from __future__ import annotations

import re

from delonghi.core import paths
from delonghi.core.artifacts import read_model, write_json
from delonghi.core.config import load_config
from delonghi.core.container import Ports, build_ports
from delonghi.core.models import (
    Book,
    DocumentKind,
    ExtractedBlock,
    ExtractedPage,
    NodeKind,
    Provenance,
    TocEntry,
    TocEntryStatus,
    VerifiedToc,
)
from delonghi.core.models.extraction import BlockType, BoundingBox, DoclingExtraction
from delonghi.core.models.structure import Node, StructureTree
from delonghi.core.steps.base import StepContext
from delonghi.core.steps.p7_structure import StructureStep
from delonghi.core.tokens import count_tokens
from tests.fakes import fake_registry

SLUG = "le-petit-prince-a71c0e94"
BOX = BoundingBox(left=0.1, top=0.3, right=0.9, bottom=0.6)


def _entry(
    entry_id: str,
    title: str,
    *,
    level: int,
    pdf_page: int,
    kind: NodeKind | None = None,
) -> TocEntry:
    return TocEntry(
        id=entry_id,
        title=title,
        level=level,
        kind=kind,
        declared_page_value=pdf_page,
        pdf_page=pdf_page,
        status=TocEntryStatus.VERIFIED,
        match_score=100.0,
        matched_text=title,
        source=Provenance.EXTRACTED,
    )


def _title_block(page: int, text: str) -> ExtractedBlock:
    return ExtractedBlock(type=BlockType.TITLE, level=1, text=text, page=page, bbox=BOX)


def _paragraph_block(page: int, text: str) -> ExtractedBlock:
    return ExtractedBlock(type=BlockType.PARAGRAPH, text=text, page=page, bbox=BOX)


def _page(index: int, block: ExtractedBlock) -> ExtractedPage:
    return ExtractedPage(index=index, blocks=[block], engine="text_layer", confidence=1.0)


def _full_text(pages: list[ExtractedPage]) -> str:
    """Texte intégral attendu, selon la convention de jointure décrite en tête de fichier."""
    return "\n".join(block.text for page in pages for block in page.blocks)


def _setup(
    entries: list[TocEntry],
    docling_pages: list[ExtractedPage],
    *,
    kind: DocumentKind = DocumentKind.BOOK,
) -> tuple[StepContext, Ports]:
    registry = fake_registry()
    config = load_config()
    ports = build_ports(config, registry)
    ports.state_store.save_book(
        Book(
            slug=SLUG, sha256="a" * 64, original_filename="x.pdf", owner_id="u1", document_kind=kind
        )
    )
    verified = VerifiedToc(entries=entries)
    write_json(ports.storage, paths.step_file(SLUG, 1, "P6", "verified.json"), verified)
    docling = DoclingExtraction(slug=SLUG, version=1, pages=docling_pages)
    write_json(ports.storage, paths.step_file(SLUG, 1, "P5", "docling.json"), docling)
    ctx = StepContext(slug=SLUG, version=1, step_id="P7", config=config, ports=ports, prompts=None)
    return ctx, ports


def _tree(ports: Ports) -> StructureTree:
    path = paths.step_file(SLUG, 1, "P7", "tree.json")
    return read_model(ports.storage, path, StructureTree)


ID_PATTERN = re.compile(r"^[a-z0-9-]+-[0-9a-f]{8}(/n\d{2})+$")


def _flatten(nodes: list[Node]) -> list[Node]:
    out: list[Node] = []
    for node in nodes:
        out.append(node)
        out.extend(_flatten(node.children))
    return out


# --- P7-01, P7-02 : profondeur variable et bornes de contenu ---------------------------------


def _two_chapters_two_sections() -> tuple[list[TocEntry], list[ExtractedPage]]:
    entries = [
        _entry("e1", "Chapitre Un", level=1, pdf_page=1, kind=NodeKind.CHAPTER),
        _entry("e2", "Section Un Un", level=2, pdf_page=3, kind=NodeKind.SECTION),
        _entry("e3", "Chapitre Deux", level=1, pdf_page=5, kind=NodeKind.CHAPTER),
        _entry("e4", "Section Deux Un", level=2, pdf_page=7, kind=NodeKind.SECTION),
    ]
    pages = [
        _page(1, _title_block(1, "Chapitre Un")),
        _page(2, _paragraph_block(2, "Texte du chapitre un avant la section.")),
        _page(3, _title_block(3, "Section Un Un")),
        _page(4, _paragraph_block(4, "Texte de la section un un.")),
        _page(5, _title_block(5, "Chapitre Deux")),
        _page(6, _paragraph_block(6, "Texte du chapitre deux avant la section.")),
        _page(7, _title_block(7, "Section Deux Un")),
        _page(8, _paragraph_block(8, "Texte de la section deux un.")),
    ]
    return entries, pages


def test_tree_depth_follows_toc_levels_and_node_content_spans_to_next_title() -> None:
    """Vérifie P7-01 : l'arbre a une profondeur variable (chapitres de niveau 1 portant
    chacun une sous-section de niveau 2 en enfant) et P7-02 : le contenu d'un nœud va de
    son titre jusqu'au titre suivant de niveau inférieur ou égal — la sous-section
    `Section Un Un` (niveau 2) s'arrête dès `Chapitre Deux` (niveau 1), sans attendre un
    autre titre de niveau 2."""
    entries, docling_pages = _two_chapters_two_sections()
    ctx, ports = _setup(entries, docling_pages)

    StructureStep().run(ctx)

    tree = _tree(ports)
    [chapter_one, chapter_two] = tree.roots
    assert chapter_one.level < chapter_one.children[0].level
    [section_one_one] = chapter_one.children
    [section_two_one] = chapter_two.children

    # Pages : chapter_one couvre 1-4 (jusqu'à la page du titre suivant de niveau <= 1).
    assert (chapter_one.page_start, chapter_one.page_end) == (1, 4)
    assert (section_one_one.page_start, section_one_one.page_end) == (3, 4)
    assert (chapter_two.page_start, chapter_two.page_end) == (5, 8)
    assert (section_two_one.page_start, section_two_one.page_end) == (7, 8)

    full_text = _full_text(docling_pages)
    assert chapter_one.char_start == full_text.index("Chapitre Un")
    assert section_one_one.char_start == full_text.index("Section Un Un")
    # La sous-section se termine juste avant le titre du chapitre suivant.
    assert section_one_one.char_end == full_text.index("Chapitre Deux")
    assert chapter_one.char_end == section_one_one.char_end
    assert chapter_two.char_start == full_text.index("Chapitre Deux")
    assert section_two_one.char_end == len(full_text)
    assert chapter_two.char_end == len(full_text)


def test_node_boundaries_are_contiguous() -> None:
    """Vérifie P7-02 : les bornes de caractères sont contiguës d'un nœud à l'autre (le
    `char_end` d'un nœud coïncide avec le `char_start` du nœud ou sous-arbre suivant),
    sans trou ni recouvrement."""
    entries, docling_pages = _two_chapters_two_sections()
    ctx, ports = _setup(entries, docling_pages)

    StructureStep().run(ctx)

    [chapter_one, chapter_two] = _tree(ports).roots
    assert chapter_one.char_end == chapter_two.char_start


# --- P7-03 : types de nœuds -------------------------------------------------------------------


def test_node_kind_follows_toc_entry_kind_or_defaults_to_other() -> None:
    """Vérifie P7-03 : le `kind` d'un nœud reprend celui suggéré par `TocEntry.kind` ; une
    entrée sans `kind` donne `NodeKind.OTHER`."""
    entries = [
        _entry("e1", "Préface", level=1, pdf_page=1, kind=NodeKind.PREFACE),
        _entry("e2", "Un chapitre sans type suggéré", level=1, pdf_page=2, kind=None),
    ]
    docling_pages = [
        _page(1, _title_block(1, "Préface")),
        _page(2, _title_block(2, "Un chapitre sans type suggéré")),
    ]
    ctx, ports = _setup(entries, docling_pages)

    StructureStep().run(ctx)

    [preface, untyped] = _tree(ports).roots
    assert preface.kind is NodeKind.PREFACE
    assert untyped.kind is NodeKind.OTHER


# --- P7-04 : identifiants stables ---------------------------------------------------------------


def test_node_ids_are_positional_and_stable_across_runs() -> None:
    """Vérifie P7-04 : les identifiants sont de la forme `{slug}/n01/n02/...` (position
    parmi les frères, pas un compteur global) et restent identiques entre deux exécutions
    successives sur les mêmes entrées."""
    entries, docling_pages = _two_chapters_two_sections()
    ctx, ports = _setup(entries, docling_pages)

    StructureStep().run(ctx)
    first_tree = _tree(ports)

    StructureStep().run(ctx)
    second_tree = _tree(ports)

    assert first_tree == second_tree

    [chapter_one, chapter_two] = first_tree.roots
    assert chapter_one.id == f"{SLUG}/n01"
    assert chapter_two.id == f"{SLUG}/n02"
    assert chapter_one.children[0].id == f"{SLUG}/n01/n01"
    assert chapter_two.children[0].id == f"{SLUG}/n02/n01"
    for node in _flatten(first_tree.roots):
        assert ID_PATTERN.match(node.id), node.id


# --- P7-05 : tokens_own + enfants = tokens_total -----------------------------------------------


def test_tokens_own_plus_children_totals_equal_tokens_total_recursively() -> None:
    """Vérifie P7-05 : pour chaque nœud, `tokens_own` plus la somme des `tokens_total` de
    ses enfants directs est égal à `tokens_total` du nœud, vérifié récursivement sur un
    arbre à deux niveaux de profondeur."""
    entries, docling_pages = _two_chapters_two_sections()
    ctx, ports = _setup(entries, docling_pages)

    StructureStep().run(ctx)

    for node in _flatten(_tree(ports).roots):
        children_total = sum(child.tokens_total for child in node.children)
        assert node.tokens_own + children_total == node.tokens_total
        assert node.tokens_own >= 0

    # Les comptages utilisent bien le tokenizer `count_tokens` (ADR-029), pas une
    # approximation arbitraire : le nœud `Chapitre Un` sans enfant ayant encore son
    # propre texte a un `tokens_own` cohérent avec celui de son propre segment de texte.
    [chapter_one, _] = _tree(ports).roots
    own_text = "Chapitre Un\nTexte du chapitre un avant la section."
    assert chapter_one.tokens_own == count_tokens(own_text)


# --- P7-06 : contenu avant la première entrée -> front_matter ----------------------------------


def test_content_before_first_toc_entry_becomes_a_front_matter_node() -> None:
    """Vérifie P7-06 : le contenu situé avant la première entrée de la TDM est rattaché à
    un nœud `front_matter`, placé en tête des racines."""
    entries = [_entry("e1", "Chapitre Un", level=1, pdf_page=3, kind=NodeKind.CHAPTER)]
    docling_pages = [
        _page(1, _paragraph_block(1, "Avant-propos du document.")),
        _page(2, _paragraph_block(2, "Suite de l'avant-propos.")),
        _page(3, _title_block(3, "Chapitre Un")),
        _page(4, _paragraph_block(4, "Texte du chapitre un.")),
    ]
    ctx, ports = _setup(entries, docling_pages)

    StructureStep().run(ctx)

    roots = _tree(ports).roots
    assert roots[0].kind is NodeKind.FRONT_MATTER
    assert (roots[0].page_start, roots[0].page_end) == (1, 2)
    assert roots[1].kind is NodeKind.CHAPTER
    assert roots[1].page_start == 3


def test_no_front_matter_node_when_first_entry_starts_at_the_beginning() -> None:
    """Vérifie P7-06 : si la première entrée de la TDM commence au tout début du document
    (aucun contenu avant elle), aucun nœud `front_matter` n'est créé."""
    entries = [_entry("e1", "Chapitre Un", level=1, pdf_page=1, kind=NodeKind.CHAPTER)]
    docling_pages = [
        _page(1, _title_block(1, "Chapitre Un")),
        _page(2, _paragraph_block(2, "Texte du chapitre un.")),
    ]
    ctx, ports = _setup(entries, docling_pages)

    StructureStep().run(ctx)

    roots = _tree(ports).roots
    assert all(node.kind is not NodeKind.FRONT_MATTER for node in roots)
    assert len(roots) == 1
    assert roots[0].kind is NodeKind.CHAPTER


# --- P7-07 : bibliography/index non résumables --------------------------------------------------


def test_bibliography_and_index_nodes_are_not_summarizable_anywhere_in_the_tree() -> None:
    """Vérifie P7-07 : un nœud dont le `kind` est `bibliography` ou `index` a
    `summarizable=False`, qu'il soit en position de racine ou d'enfant imbriqué."""
    entries = [
        _entry("e1", "Chapitre Un", level=1, pdf_page=1, kind=NodeKind.CHAPTER),
        _entry("e2", "Bibliographie du chapitre", level=2, pdf_page=2, kind=NodeKind.BIBLIOGRAPHY),
        _entry("e3", "Index général", level=1, pdf_page=3, kind=NodeKind.INDEX),
    ]
    docling_pages = [
        _page(1, _title_block(1, "Chapitre Un")),
        _page(2, _title_block(2, "Bibliographie du chapitre")),
        _page(3, _title_block(3, "Index général")),
    ]
    ctx, ports = _setup(entries, docling_pages)

    StructureStep().run(ctx)

    tree = _tree(ports)
    chapter_one, index_node = tree.roots
    [bibliography_node] = chapter_one.children
    assert bibliography_node.kind is NodeKind.BIBLIOGRAPHY
    assert bibliography_node.summarizable is False
    assert index_node.kind is NodeKind.INDEX
    assert index_node.summarizable is False
    assert chapter_one.summarizable is True


# --- P7-08 : document article --------------------------------------------------------------------


def test_article_tree_reduces_to_a_single_other_root_covering_the_whole_document() -> None:
    """Vérifie P7-08 : pour un document `article`, l'arbre se réduit à un unique nœud
    racine de type `other` couvrant tout le contenu du document."""
    docling_pages = [
        _page(1, _paragraph_block(1, "Premier paragraphe de l'article.")),
        _page(2, _paragraph_block(2, "Second paragraphe de l'article.")),
    ]
    ctx, ports = _setup([], docling_pages, kind=DocumentKind.ARTICLE)

    StructureStep().run(ctx)

    [root] = _tree(ports).roots
    full_text = _full_text(docling_pages)
    assert root.kind is NodeKind.OTHER
    assert (root.page_start, root.page_end) == (1, 2)
    assert (root.char_start, root.char_end) == (0, len(full_text))
    assert root.tokens_total == count_tokens(full_text)


def test_article_tree_may_keep_docling_titles_as_non_summarizable_children() -> None:
    """Vérifie P7-08 : pour un document `article`, les titres détectés par Docling
    peuvent être conservés comme nœuds enfants non résumables du nœud racine unique, pour
    le chunking futur (P12)."""
    docling_pages = [
        _page(1, _title_block(1, "Introduction")),
        _page(2, _paragraph_block(2, "Contenu de l'introduction.")),
    ]
    ctx, ports = _setup([], docling_pages, kind=DocumentKind.ARTICLE)

    StructureStep().run(ctx)

    [root] = _tree(ports).roots
    assert root.kind is NodeKind.OTHER
    assert (root.page_start, root.page_end) == (1, 2)
    for child in root.children:
        assert child.summarizable is False
    if root.children:
        assert any(child.title == "Introduction" for child in root.children)


# --- P7-05 : pas de coupure en milieu de mot (robustesse de la recherche de position) ----------


def test_a_title_that_is_a_substring_of_a_larger_word_elsewhere_is_not_mismatched() -> None:
    """Vérifie P7-05 : la recherche de position d'un titre ignore une occurrence en plein
    milieu d'un autre mot (ici "national" dans "international"), pour ne jamais produire
    une coupure qui romprait l'additivité du comptage de tokens et casserait l'invariant
    `tokens_own` + enfants = `tokens_total`."""
    entries = [_entry("e1", "national", level=1, pdf_page=1, kind=NodeKind.CHAPTER)]
    docling_pages = [
        _page(1, _paragraph_block(1, "Un mot international ici.")),
        _page(2, _title_block(2, "national")),
        _page(3, _paragraph_block(3, "Texte du chapitre national.")),
    ]
    ctx, ports = _setup(entries, docling_pages)

    StructureStep().run(ctx)

    [front_matter, node] = _tree(ports).roots
    assert front_matter.kind is NodeKind.FRONT_MATTER
    full_text = _full_text(docling_pages)
    after_international = full_text.index("international") + len("international")
    assert node.char_start == full_text.index("national", after_international)
    assert node.tokens_own >= 0
