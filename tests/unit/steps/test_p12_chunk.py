"""Tests de l'étape P12 — chunking hybride : limites de nœud, taille et recouvrement,
coupures aux paragraphes puis aux phrases, tableaux jamais coupés, champs du chunk,
identifiant stable, stockage JSONL (P12-01 à P12-08, GEN-01)."""

from __future__ import annotations

import hashlib

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from delonghi.core import paths
from delonghi.core.artifacts import read_jsonl, write_json
from delonghi.core.config import load_config
from delonghi.core.container import Ports, build_ports
from delonghi.core.docling_text import document_block_spans
from delonghi.core.models import (
    Book,
    BoundingBox,
    Chunk,
    ExtractedBlock,
    ExtractedPage,
    NodeKind,
    RightsLevel,
    StepStatus,
    SummaryPlan,
    SummaryPlanResult,
    SummaryStrategy,
    SummaryUnit,
    UnitKind,
)
from delonghi.core.models.extraction import BlockType, DoclingExtraction
from delonghi.core.models.provenance import Provenance
from delonghi.core.models.structure import Node, StructureTree
from delonghi.core.steps.base import StepContext
from delonghi.core.steps.p12_chunk import ChunkStep
from delonghi.core.text.normalize import normalize
from delonghi.core.tokens import count_tokens
from tests.fakes import fake_registry

SLUG = "le-petit-prince-a71c0e94"
BOX = BoundingBox(left=0.1, top=0.3, right=0.9, bottom=0.6)


# --- construction helpers -------------------------------------------------------------------


def _block(type_: BlockType, text: str, page: int, *, level: int | None = None) -> ExtractedBlock:
    return ExtractedBlock(type=type_, level=level, text=text, page=page, bbox=BOX)


def _pages(blocks_by_page: list[list[ExtractedBlock]]) -> list[ExtractedPage]:
    return [
        ExtractedPage(index=i + 1, blocks=blocks, engine="text_layer", confidence=1.0)
        for i, blocks in enumerate(blocks_by_page)
    ]


def _leaf(
    node_id: str,
    title: str,
    pages: list[ExtractedPage],
    covered_blocks: list[ExtractedBlock],
    *,
    children: list[Node] | None = None,
) -> Node:
    """Builds a leaf (or non-leaf, if `children` given) `Node` whose character range
    exactly covers `covered_blocks`, computed through `document_block_spans` so the
    range matches the real join rule used by the full text."""
    spans = document_block_spans(pages)
    covered_spans = [
        s for s in spans if any(s.text == b.text and s.page == b.page for b in covered_blocks)
    ]
    assert covered_spans, "covered_blocks must be a subset of the pages' blocks"
    char_start = min(s.char_start for s in covered_spans)
    char_end = max(s.char_end for s in covered_spans)
    pages_covered = [s.page for s in covered_spans]
    return Node(
        id=node_id,
        kind=NodeKind.CHAPTER,
        title=title,
        level=1,
        page_start=min(pages_covered),
        page_end=max(pages_covered),
        char_start=char_start,
        char_end=char_end,
        tokens_own=sum(count_tokens(b.text) for b in covered_blocks),
        tokens_total=sum(count_tokens(b.text) for b in covered_blocks),
        summarizable=True,
        children=children or [],
    )


def _words(word: str, n: int) -> str:
    return " ".join([word] * n)


def _setup(
    roots: list[Node],
    docling_pages: list[ExtractedPage],
    *,
    plan: SummaryPlan | None = None,
    book: Book | None = None,
    max_tokens: int | None = None,
    overlap_tokens: int | None = None,
    inject_titles: bool | None = None,
) -> tuple[StepContext, Ports]:
    registry = fake_registry()
    chunk_overrides: dict[str, object] = {}
    if max_tokens is not None:
        chunk_overrides["max_tokens"] = max_tokens
    if overlap_tokens is not None:
        chunk_overrides["overlap_tokens"] = overlap_tokens
    if inject_titles is not None:
        chunk_overrides["inject_titles"] = inject_titles
    config = load_config({"steps": {"chunk": chunk_overrides}} if chunk_overrides else {})
    ports = build_ports(config, registry)
    if book is not None:
        ports.state_store.save_book(book)
    write_json(
        ports.storage,
        paths.step_file(SLUG, 1, "P5", "docling.json"),
        DoclingExtraction(slug=SLUG, version=1, pages=docling_pages),
    )
    write_json(
        ports.storage,
        paths.step_file(SLUG, 1, "P7", "tree.json"),
        StructureTree(slug=SLUG, version=1, roots=roots),
    )
    write_json(
        ports.storage,
        paths.step_file(SLUG, 1, "P8", "plan.json"),
        SummaryPlanResult(slug=SLUG, version=1, plan=plan or _plan([])),
    )
    ctx = StepContext(slug=SLUG, version=1, step_id="P12", config=config, ports=ports, prompts=None)
    return ctx, ports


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


def _plan(units: list[SummaryUnit]) -> SummaryPlan:
    from delonghi.core.models import SummaryLevel

    return SummaryPlan(
        strategy=SummaryStrategy.CHAPTERS,
        rationale="r",
        units=units,
        levels=[SummaryLevel.UNIT, SummaryLevel.BOOK],
        source=Provenance.EXTRACTED,
    )


def _chunks(ports: Ports) -> list[Chunk]:
    path = paths.step_file(SLUG, 1, "P12", "chunks.jsonl")
    return read_jsonl(ports.storage, path, Chunk)


# --- P12-01 : chunking uniquement dans les nœuds feuilles, jamais au travers d'une frontière ----


def test_chunks_only_come_from_leaf_nodes_never_from_their_non_leaf_ancestor() -> None:
    """Vérifie P12-01 : seuls les nœuds feuilles (sans enfants) produisent des chunks ;
    un nœud ayant des enfants, même couvrant le même texte, n'en produit aucun."""
    text_a = "Chapitre Un contenu."
    text_b = "Chapitre Deux contenu."
    block_a = _block(BlockType.PARAGRAPH, text_a, 1)
    block_b = _block(BlockType.PARAGRAPH, text_b, 1)
    pages = _pages([[block_a, block_b]])
    leaf_a = _leaf("a", "Chapitre Un", pages, [block_a])
    leaf_b = _leaf("b", "Chapitre Deux", pages, [block_b])
    root = _leaf("part1", "Partie I", pages, [block_a, block_b], children=[leaf_a, leaf_b])

    ctx, ports = _setup([root], pages, book=_book())
    ChunkStep().run(ctx)

    chunks = _chunks(ports)
    node_ids = {c.node_id for c in chunks}
    assert node_ids == {"a", "b"}
    assert "part1" not in node_ids


def test_no_chunk_crosses_a_leaf_node_boundary() -> None:
    """Vérifie P12-01 : aucun chunk ne contient de texte provenant de deux nœuds
    feuilles différents, ni de texte hors des bornes de son nœud."""
    text_a = "Premier chapitre très court."
    text_b = "Second chapitre très court aussi."
    block_a = _block(BlockType.PARAGRAPH, text_a, 1)
    block_b = _block(BlockType.PARAGRAPH, text_b, 1)
    pages = _pages([[block_a, block_b]])
    leaf_a = _leaf("a", "Chapitre Un", pages, [block_a])
    leaf_b = _leaf("b", "Chapitre Deux", pages, [block_b])

    ctx, ports = _setup([leaf_a, leaf_b], pages, book=_book())
    ChunkStep().run(ctx)

    chunks = _chunks(ports)
    for chunk in chunks:
        node = leaf_a if chunk.node_id == "a" else leaf_b
        assert node.char_start <= chunk.char_start
        assert chunk.char_end <= node.char_end
        other_text = text_b if chunk.node_id == "a" else text_a
        assert other_text not in chunk.text


# --- P12-02, P12-03 : empaquetage glouton, recouvrement par blocs/phrases entiers ----------------


def test_default_size_and_overlap_match_spec_defaults() -> None:
    """Vérifie P12-02 : la taille maximale par défaut est 512 tokens et le recouvrement
    par défaut est 64 tokens (valeurs configurables)."""
    settings_ = load_config().steps.chunk
    assert settings_.max_tokens == 512
    assert settings_.overlap_tokens == 64


def test_overlap_repeats_whole_trailing_blocks_reaching_at_least_overlap_tokens() -> None:
    """Vérifie P12-02 : entre deux chunks consécutifs d'un même nœud, le second reprend
    en entier les derniers blocs du premier dont la somme atteint au moins
    `overlap_tokens`, jamais une troncature partielle d'un bloc."""
    text_a = _words("alpha", 20)
    text_b = _words("beta", 8)
    text_c = "gamma"
    tokens_a = count_tokens(text_a)
    tokens_b = count_tokens(text_b)
    tokens_c = count_tokens(text_c)
    assert tokens_c < tokens_a  # ensures block_b + block_c still fits in max_tokens

    block_a = _block(BlockType.PARAGRAPH, text_a, 1)
    block_b = _block(BlockType.PARAGRAPH, text_b, 1)
    block_c = _block(BlockType.PARAGRAPH, text_c, 1)
    pages = _pages([[block_a, block_b, block_c]])
    leaf = _leaf("a", "Chapitre Un", pages, [block_a, block_b, block_c])

    ctx, ports = _setup(
        [leaf],
        pages,
        book=_book(),
        max_tokens=tokens_a + tokens_b,
        overlap_tokens=tokens_b,
    )
    ChunkStep().run(ctx)

    chunks = [c for c in _chunks(ports) if c.node_id == "a"]
    assert len(chunks) == 2
    assert chunks[0].text == f"{text_a}\n{text_b}"
    # The second chunk opens by repeating block_b whole (not a partial slice of it),
    # then packs block_c after it; block_a never reappears.
    assert chunks[1].text == f"{text_b}\n{text_c}"
    assert text_a not in chunks[1].text


def test_table_block_never_merges_with_surrounding_blocks_and_restarts_after() -> None:
    """Vérifie P12-03 : un bloc `TABLE` ferme le chunk courant, forme toujours son
    propre chunk, et le chunk suivant après la table ne reprend aucun recouvrement
    issu d'avant la table."""
    text_p1 = "Paragraphe avant le tableau."
    text_table = "Cellule 1 | Cellule 2"
    text_p2 = "Paragraphe après le tableau."
    block_p1 = _block(BlockType.PARAGRAPH, text_p1, 1)
    block_table = _block(BlockType.TABLE, text_table, 1)
    block_p2 = _block(BlockType.PARAGRAPH, text_p2, 1)
    pages = _pages([[block_p1, block_table, block_p2]])
    leaf = _leaf("a", "Chapitre Un", pages, [block_p1, block_table, block_p2])

    ctx, ports = _setup([leaf], pages, book=_book(), max_tokens=512, overlap_tokens=64)
    ChunkStep().run(ctx)

    chunks = [c for c in _chunks(ports) if c.node_id == "a"]
    assert len(chunks) == 3
    assert chunks[0].text == text_p1
    assert chunks[1].text == text_table
    assert chunks[1].oversized is False
    assert chunks[2].text == text_p2
    # No overlap crosses the table in either direction.
    assert text_p1 not in chunks[2].text
    assert text_table not in chunks[2].text
    assert text_table not in chunks[0].text


def test_table_longer_than_max_tokens_is_marked_oversized() -> None:
    """Vérifie P12-03 : un tableau dont le texte dépasse `max_tokens` forme à lui seul
    un chunk marqué `oversized: true`."""
    text_table = _words("cellule", 50)
    block_table = _block(BlockType.TABLE, text_table, 1)
    pages = _pages([[block_table]])
    leaf = _leaf("a", "Chapitre Un", pages, [block_table])

    ctx, ports = _setup([leaf], pages, book=_book(), max_tokens=5, overlap_tokens=2)
    ChunkStep().run(ctx)

    chunks = [c for c in _chunks(ports) if c.node_id == "a"]
    assert len(chunks) == 1
    assert chunks[0].oversized is True
    assert chunks[0].tokens > 5
    assert chunks[0].text == text_table


def test_non_table_chunk_is_never_marked_oversized_even_when_unsplittable() -> None:
    """Vérifie P12-03 : un chunk non-tableau (par exemple, une phrase unique sans
    frontière de coupure, plus longue que `max_tokens`) n'est jamais marqué
    `oversized`, même s'il dépasse la taille maximale."""
    text_p = _words("mot", 50)  # one sentence, no terminal punctuation to split on
    block_p = _block(BlockType.PARAGRAPH, text_p, 1)
    pages = _pages([[block_p]])
    leaf = _leaf("a", "Chapitre Un", pages, [block_p])

    ctx, ports = _setup([leaf], pages, book=_book(), max_tokens=5, overlap_tokens=2)
    ChunkStep().run(ctx)

    chunks = [c for c in _chunks(ports) if c.node_id == "a"]
    assert len(chunks) == 1
    assert chunks[0].tokens > 5
    assert chunks[0].oversized is False


def test_block_fitting_within_max_tokens_is_never_split_into_sentences() -> None:
    """Vérifie P12-03 : les coupures se font en priorité aux frontières de paragraphes ;
    un bloc qui tient entier dans `max_tokens` n'est jamais découpé en phrases, même
    s'il en contient plusieurs."""
    text_p = "Phrase une. Phrase deux. Phrase trois."
    block_p = _block(BlockType.PARAGRAPH, text_p, 1)
    pages = _pages([[block_p]])
    leaf = _leaf("a", "Chapitre Un", pages, [block_p])

    ctx, ports = _setup([leaf], pages, book=_book(), max_tokens=512, overlap_tokens=64)
    ChunkStep().run(ctx)

    chunks = [c for c in _chunks(ports) if c.node_id == "a"]
    assert len(chunks) == 1
    assert chunks[0].text == text_p


@pytest.mark.parametrize("separator", [". ", "! ", "? ", "؟ ", "۔ "])
def test_oversized_block_is_split_at_sentence_boundaries(separator: str) -> None:
    """Vérifie P12-03 : un bloc trop long pour `max_tokens` est découpé en phrases, la
    coupure se faisant après `.`, `!`, `?`, `؟` ou `۔` suivi d'un espace, jamais au
    milieu d'une phrase."""
    punctuation = separator.rstrip()
    sentence_one = _words("alpha", 10) + punctuation
    sentence_two = _words("beta", 10) + punctuation
    text_p = sentence_one + " " + sentence_two
    block_p = _block(BlockType.PARAGRAPH, text_p, 1)
    pages = _pages([[block_p]])
    tokens_one = count_tokens(sentence_one)
    leaf = _leaf("a", "Chapitre Un", pages, [block_p])

    ctx, ports = _setup([leaf], pages, book=_book(), max_tokens=tokens_one, overlap_tokens=1)
    ChunkStep().run(ctx)

    chunks = [c for c in _chunks(ports) if c.node_id == "a"]
    assert len(chunks) == 2
    assert chunks[0].text == sentence_one
    assert chunks[1].text.endswith(sentence_two)
    # Never a mid-sentence cut: each resulting chunk's text is a whole sentence.
    for c in chunks:
        assert c.text.strip() == c.text


# --- Hypothesis : propriété "taille au plus max_tokens" (P12-02) --------------------------------


_sentence_strategy = st.lists(
    st.text(alphabet=st.characters(whitelist_categories=("Ll",)), min_size=1, max_size=8),
    min_size=1,
    max_size=12,
).map(lambda words: " ".join(words) + ".")


@settings(max_examples=25, deadline=None)
@given(sentences=st.lists(_sentence_strategy, min_size=1, max_size=20))
def test_non_table_non_oversized_chunks_never_exceed_configured_max_tokens(
    sentences: list[str],
) -> None:
    """Vérifie P12-02 : propriété vérifiée par Hypothesis sur des textes générés — tout
    chunk non-tableau et non `oversized` produit par `ChunkStep.run` a un nombre de
    tokens inférieur ou égal à `max_tokens` configuré (512 par défaut)."""
    text_p = " ".join(sentences)
    block_p = _block(BlockType.PARAGRAPH, text_p, 1)
    pages = _pages([[block_p]])
    leaf = _leaf("a", "Chapitre Un", pages, [block_p])

    ctx, ports = _setup([leaf], pages, book=_book())
    max_tokens = ctx.config.steps.chunk.max_tokens

    ChunkStep().run(ctx)

    for chunk in _chunks(ports):
        if not chunk.oversized:
            assert chunk.tokens <= max_tokens


# --- P12-04 : `text` et `text_with_titles` -------------------------------------------------------


def test_text_with_titles_prefixes_text_with_the_breadcrumb_joined_by_arrow() -> None:
    """Vérifie P12-04 : `text_with_titles` est préfixé par le chemin de titres du nœud,
    de la racine jusqu'au nœud, séparés par ` > `."""
    text_a = "Contenu du chapitre."
    block_a = _block(BlockType.PARAGRAPH, text_a, 1)
    pages = _pages([[block_a]])
    leaf = _leaf("a", "Chapitre Un", pages, [block_a])
    root = Node(
        id="part1",
        kind=NodeKind.PART,
        title="Partie I",
        level=1,
        page_start=1,
        page_end=1,
        char_start=leaf.char_start,
        char_end=leaf.char_end,
        tokens_own=0,
        tokens_total=leaf.tokens_own,
        summarizable=True,
        children=[leaf],
    )

    ctx, ports = _setup([root], pages, book=_book())
    ChunkStep().run(ctx)

    [chunk] = _chunks(ports)
    assert chunk.node_path == ["Partie I", "Chapitre Un"]
    assert chunk.text == text_a
    assert chunk.text_with_titles == "Partie I > Chapitre Un > " + text_a


def test_inject_titles_disabled_leaves_text_with_titles_equal_to_text() -> None:
    """Vérifie P12-04 : lorsque `inject_titles` est désactivé, `text_with_titles` est
    identique à `text`, sans préfixe de titres."""
    text_a = "Contenu du chapitre."
    block_a = _block(BlockType.PARAGRAPH, text_a, 1)
    pages = _pages([[block_a]])
    leaf = _leaf("a", "Chapitre Un", pages, [block_a])

    ctx, ports = _setup([leaf], pages, book=_book(), inject_titles=False)
    ChunkStep().run(ctx)

    [chunk] = _chunks(ports)
    assert chunk.text_with_titles == chunk.text
    assert " > " not in chunk.text_with_titles


# --- P12-05 : champs obligatoires du chunk --------------------------------------------------------


def test_chunk_carries_every_required_field() -> None:
    """Vérifie P12-05 : chaque chunk comporte `id`, `slug`, `version`, `node_id`,
    `node_path`, `unit_id`, `page_start`, `page_end`, `char_start`, `char_end`,
    `tokens`, `language`, `text_hash` (SHA-256 du texte normalisé) et `rights_level`."""
    text_a = "Premier bloc sur la page un."
    text_b = "Second bloc sur la page deux."
    block_a = _block(BlockType.PARAGRAPH, text_a, 1)
    block_b = _block(BlockType.PARAGRAPH, text_b, 2)
    pages = _pages([[block_a], [block_b]])
    leaf = _leaf("a", "Chapitre Un", pages, [block_a, block_b])
    plan = _plan(
        [SummaryUnit(id="u01", kind=UnitKind.NODE, nodes=["a"], title="t", tokens=5, rationale="r")]
    )
    book = _book(main_language="ara", rights_level=RightsLevel.PUBLIC_DOMAIN)

    ctx, ports = _setup([leaf], pages, plan=plan, book=book, max_tokens=512, overlap_tokens=64)
    ChunkStep().run(ctx)

    [chunk] = _chunks(ports)
    assert chunk.id
    assert chunk.slug == SLUG
    assert chunk.version == 1
    assert chunk.node_id == "a"
    assert chunk.node_path == ["Chapitre Un"]
    assert chunk.unit_id == "u01"
    assert chunk.page_start == 1
    assert chunk.page_end == 2
    assert chunk.char_start == leaf.char_start
    assert chunk.char_end == leaf.char_end
    assert chunk.tokens == count_tokens(f"{text_a}\n{text_b}")
    assert chunk.language == "ara"
    assert chunk.text_hash == hashlib.sha256(normalize(chunk.text).encode()).hexdigest()
    assert chunk.rights_level is RightsLevel.PUBLIC_DOMAIN


def test_unit_id_is_none_when_no_plan_unit_covers_the_node() -> None:
    """Vérifie P12-05 : `unit_id` reste `None` lorsqu'aucune unité du plan P8 ne couvre
    le nœud du chunk (plan absent ou unité couvrant un autre nœud)."""
    text_a = "Contenu du chapitre."
    block_a = _block(BlockType.PARAGRAPH, text_a, 1)
    pages = _pages([[block_a]])
    leaf = _leaf("a", "Chapitre Un", pages, [block_a])

    ctx, ports = _setup([leaf], pages, book=_book())
    ChunkStep().run(ctx)

    [chunk] = _chunks(ports)
    assert chunk.unit_id is None


def test_language_and_rights_level_fall_back_to_book_defaults() -> None:
    """Vérifie P12-05 : à défaut de `main_language` connu sur le livre, la langue du
    chunk est `und` ; à défaut de `rights_level`, le défaut du modèle `Book`
    (`copyrighted`) est utilisé."""
    text_a = "Contenu du chapitre."
    block_a = _block(BlockType.PARAGRAPH, text_a, 1)
    pages = _pages([[block_a]])
    leaf = _leaf("a", "Chapitre Un", pages, [block_a])
    book = Book(slug=SLUG, sha256="a" * 64, original_filename="x.pdf", owner_id="u1")

    ctx, ports = _setup([leaf], pages, book=book)
    ChunkStep().run(ctx)

    [chunk] = _chunks(ports)
    assert chunk.language == "und"
    assert chunk.rights_level is RightsLevel.COPYRIGHTED


# --- P12-06 : identifiant stable -------------------------------------------------------------


def test_chunk_id_format_and_stability_across_two_runs_with_identical_input() -> None:
    """Vérifie P12-06 : l'identifiant est de la forme
    `{node_id}:{index:03d}:{text_hash[:12]}` et reste identique entre deux exécutions
    tant que l'entrée ne change pas."""
    text_a = "Contenu du chapitre."
    block_a = _block(BlockType.PARAGRAPH, text_a, 1)
    pages = _pages([[block_a]])
    leaf = _leaf("a", "Chapitre Un", pages, [block_a])

    ctx, ports = _setup([leaf], pages, book=_book())
    ChunkStep().run(ctx)
    first_ids = [c.id for c in _chunks(ports)]

    ctx2, ports2 = _setup([leaf], pages, book=_book())
    ChunkStep().run(ctx2)
    second_ids = [c.id for c in _chunks(ports2)]

    assert first_ids == second_ids
    [chunk] = _chunks(ports)
    assert chunk.id == f"a:000:{chunk.text_hash[:12]}"


def test_chunk_id_changes_when_the_node_text_changes() -> None:
    """Vérifie P12-06 : l'identifiant change lorsque le texte du nœud (donc son
    `text_hash`) change, toutes choses égales par ailleurs."""
    block_1 = _block(BlockType.PARAGRAPH, "Première version du contenu.", 1)
    pages_1 = _pages([[block_1]])
    leaf_1 = _leaf("a", "Chapitre Un", pages_1, [block_1])
    ctx1, ports1 = _setup([leaf_1], pages_1, book=_book())
    ChunkStep().run(ctx1)
    [chunk1] = _chunks(ports1)

    block_2 = _block(BlockType.PARAGRAPH, "Seconde version du contenu, différente.", 1)
    pages_2 = _pages([[block_2]])
    leaf_2 = _leaf("a", "Chapitre Un", pages_2, [block_2])
    ctx2, ports2 = _setup([leaf_2], pages_2, book=_book())
    ChunkStep().run(ctx2)
    [chunk2] = _chunks(ports2)

    assert chunk1.id != chunk2.id
    assert chunk1.text_hash != chunk2.text_hash


def test_each_leaf_node_starts_its_own_chunk_index_at_zero() -> None:
    """Vérifie P12-06 : la position dans l'identifiant est relative à chaque nœud
    feuille, pas une numérotation globale des chunks du document."""
    block_a = _block(BlockType.PARAGRAPH, "Chapitre Un, contenu bref.", 1)
    block_b = _block(BlockType.PARAGRAPH, "Chapitre Deux, contenu bref.", 1)
    pages = _pages([[block_a, block_b]])
    leaf_a = _leaf("a", "Chapitre Un", pages, [block_a])
    leaf_b = _leaf("b", "Chapitre Deux", pages, [block_b])

    ctx, ports = _setup([leaf_a, leaf_b], pages, book=_book())
    ChunkStep().run(ctx)

    chunks = _chunks(ports)
    assert chunks[0].id.startswith("a:000:")
    assert any(c.id.startswith("b:000:") for c in chunks)


# --- P12-08 : stockage JSONL, seul le compte dans l'état -----------------------------------------


def test_chunks_are_stored_as_jsonl_and_only_their_count_and_path_go_to_the_book() -> None:
    """Vérifie P12-08 : les chunks sont stockés en JSONL sous `12_chunks/chunks.jsonl` ;
    `Book` ne conserve que `chunks_uri` et `chunk_count`, jamais la liste des chunks."""
    text_a = "Contenu du chapitre un."
    text_b = "Contenu du chapitre deux."
    block_a = _block(BlockType.PARAGRAPH, text_a, 1)
    block_b = _block(BlockType.PARAGRAPH, text_b, 1)
    pages = _pages([[block_a, block_b]])
    leaf_a = _leaf("a", "Chapitre Un", pages, [block_a])
    leaf_b = _leaf("b", "Chapitre Deux", pages, [block_b])
    book = _book()

    ctx, ports = _setup([leaf_a, leaf_b], pages, book=book)
    result = ChunkStep().run(ctx)

    expected_path = paths.step_file(SLUG, 1, "P12", "chunks.jsonl")
    assert result.artifacts == [expected_path]
    assert result.status is StepStatus.DONE
    assert ports.storage.exists(expected_path)
    raw = ports.storage.read(expected_path).decode()
    lines = [line for line in raw.splitlines() if line.strip()]
    assert len(lines) == len(_chunks(ports))

    saved = ports.state_store.get_book(SLUG)
    assert saved is not None
    assert saved.chunks_uri == expected_path
    assert saved.chunk_count == len(_chunks(ports))
    assert not hasattr(saved, "chunks")


def test_step_identity_and_dependencies() -> None:
    """Vérifie le contrat STEP-01 de l'étape : identifiant `P12`, dépendances `P5`,
    `P7`, `P8`."""
    assert ChunkStep.id == "P12"
    assert ChunkStep.depends_on == ("P5", "P7", "P8")


# --- GEN-01 : aucun calcul d'embedding, aucun index -----------------------------------------------


def test_chunk_model_has_no_vector_or_embedding_field() -> None:
    """Vérifie GEN-01 : le modèle `Chunk` ne porte aucun champ vecteur/embedding."""
    field_names = set(Chunk.model_fields)
    assert not any("embedding" in name or "vector" in name for name in field_names)


def test_no_embeddings_port_exists_for_the_step_to_call() -> None:
    """Vérifie GEN-01 : le système ne dispose d'aucun port d'embeddings ou d'index que
    l'étape pourrait invoquer."""
    from delonghi.core.container import PORT_PROTOCOLS

    assert not any("embed" in name or "index" in name for name in PORT_PROTOCOLS)
