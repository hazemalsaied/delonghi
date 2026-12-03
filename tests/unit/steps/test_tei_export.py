"""Tests unitaires de l'export TEI (P13) : document complet, `teiHeader`, divisions
`front`/`body`/`back`, pagination (`pb`), résumés (`div type="summary"`) et validation
RelaxNG (P13-05, P13-06, P13-07)."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from lxml import etree

from delonghi.core.docling_text import document_block_spans
from delonghi.core.models import (
    BlockType,
    Book,
    BoundingBox,
    DoclingExtraction,
    ExtractedBlock,
    ExtractedPage,
    GeneratedBy,
    Node,
    NodeKind,
    NumberingSystem,
    OffsetSegment,
    StructureTree,
    Summary,
    SummaryLevel,
)
from delonghi.core.models.metadata import ExplicitMetadata
from delonghi.core.models.provenance import Field
from delonghi.core.steps.p13_export.tei_export import SCHEMA_PATH, export_tei, validate_tei

NOW = datetime(2026, 1, 1, tzinfo=UTC)
SLUG = "livre-a71c0e94"
TEI_NS = "http://www.tei-c.org/ns/1.0"
XML_NS = "http://www.w3.org/XML/1998/namespace"


def _q(tag: str) -> str:
    return f"{{{TEI_NS}}}{tag}"


def _xml_attr(element: Any, name: str) -> str | None:
    value = element.get(f"{{{XML_NS}}}{name}")
    return value  # type: ignore[no-any-return]


def _field(value: Any) -> Field:
    return Field(value=value, source="page:1", updated_at=NOW)


def _book(**overrides: Any) -> Book:
    data: dict[str, Any] = {
        "slug": SLUG,
        "sha256": "a" * 64,
        "original_filename": "x.pdf",
        "owner_id": "u1",
    }
    data.update(overrides)
    return Book(**data)


def _explicit(**fields: Any) -> ExplicitMetadata:
    return ExplicitMetadata(slug=SLUG, version=1, fields={k: _field(v) for k, v in fields.items()})


def _node(
    node_id: str,
    kind: NodeKind,
    title: str = "",
    children: list[Node] | None = None,
    char_start: int = 0,
    char_end: int = 0,
) -> Node:
    return Node(
        id=node_id,
        kind=kind,
        title=title,
        level=1,
        page_start=1,
        page_end=1,
        char_start=char_start,
        char_end=char_end,
        tokens_own=0,
        tokens_total=0,
        children=children or [],
    )


def _tree(roots: list[Node]) -> StructureTree:
    return StructureTree(slug=SLUG, version=1, roots=roots)


def _summary(
    target_id: str, text: str, provider: str = "deepseek", model: str = "deepseek-chat"
) -> Summary:
    return Summary(
        id=f"sum-{target_id}",
        target_id=target_id,
        level=SummaryLevel.UNIT,
        language="fra",
        text=text,
        generated_by=GeneratedBy(provider=provider, model=model, prompt_version="v1"),
    )


def _bbox() -> BoundingBox:
    return BoundingBox(left=0.0, top=0.0, right=1.0, bottom=1.0)


def _docling(pages: list[ExtractedPage]) -> DoclingExtraction:
    return DoclingExtraction(slug=SLUG, version=1, pages=pages)


def _root(xml_bytes: bytes) -> Any:
    return etree.fromstring(xml_bytes)


def _export(
    *,
    book: Book | None = None,
    explicit: ExplicitMetadata | None = None,
    tree: StructureTree | None = None,
    docling: DoclingExtraction | None = None,
    summaries: list[Summary] | None = None,
    keywords: list[str] | None = None,
) -> bytes:
    return export_tei(
        book if book is not None else _book(),
        explicit if explicit is not None else _explicit(),
        tree if tree is not None else _tree([]),
        docling if docling is not None else _docling([]),
        summaries if summaries is not None else [],
        keywords if keywords is not None else [],
    )


# --- document shell: UTF-8, default namespace, @xml:lang (P13-06) --------------------------


def test_document_is_utf8_with_xml_declaration_and_default_tei_namespace() -> None:
    """Vérifie P13-05, P13-06 : le document produit porte une déclaration XML UTF-8,
    utilise le namespace TEI par défaut (aucun préfixe `ns0:`), et sa racine est `TEI`."""
    xml_bytes = _export()

    header = xml_bytes.split(b"?>", 1)[0]
    assert xml_bytes.startswith(b"<?xml")
    assert b"utf-8" in header.lower()
    assert b"ns0:" not in xml_bytes
    root = _root(xml_bytes)
    assert root.tag == _q("TEI")


def test_tei_root_xml_lang_uses_the_books_main_language() -> None:
    """Vérifie P13-06 : `TEI/@xml:lang` reprend `book.main_language`."""
    root = _root(_export(book=_book(main_language="fra")))

    assert _xml_attr(root, "lang") == "fra"


def test_tei_root_xml_lang_falls_back_to_und_when_main_language_is_unknown() -> None:
    """Vérifie P13-06 : à défaut de `book.main_language`, `TEI/@xml:lang` vaut `und`."""
    root = _root(_export(book=_book(main_language=None)))

    assert _xml_attr(root, "lang") == "und"


# --- titleStmt: title, authors, respStmt (P13-06, P13-07) -----------------------------------


def test_titlestmt_title_and_authors_come_from_explicit_metadata() -> None:
    """Vérifie P13-06 : `titleStmt/title` et `titleStmt/author*` reprennent les champs
    explicites `title` et `authors`."""
    explicit = _explicit(title="Le Petit Prince", authors=["Antoine de Saint-Exupéry", "Autre"])
    root = _root(_export(explicit=explicit))

    title_el = root.find(f".//{_q('titleStmt')}/{_q('title')}")
    assert title_el.text == "Le Petit Prince"
    authors = root.findall(f".//{_q('titleStmt')}/{_q('author')}")
    assert [a.text for a in authors] == ["Antoine de Saint-Exupéry", "Autre"]


def test_titlestmt_title_falls_back_to_the_books_slug_when_missing() -> None:
    """Vérifie P13-06 : à défaut de `title` explicite, `titleStmt/title` replie sur
    `book.slug`."""
    root = _root(_export(explicit=_explicit(), book=_book()))

    title_el = root.find(f".//{_q('titleStmt')}/{_q('title')}")
    assert title_el.text == SLUG


def test_respstmt_one_per_distinct_provider_model_pair_in_first_appearance_order() -> None:
    """Vérifie P13-07 : un `respStmt` par couple `(provider, model)` distinct rencontré
    dans `generated_by` des résumés, dans l'ordre de première apparition, avec
    `@xml:id` `resp-N` 1-indexé, `resp` = « generated by » et `name` =
    `{provider}/{model}`."""
    na = _node("a", NodeKind.CHAPTER, "A")
    nb = _node("b", NodeKind.CHAPTER, "B")
    nc = _node("c", NodeKind.CHAPTER, "C")
    root_node = _node("root", NodeKind.PART, "Root", children=[na, nb, nc])
    summaries = [
        _summary("a", "R1", provider="deepseek", model="deepseek-chat"),
        _summary("b", "R2", provider="deepseek", model="deepseek-chat"),
        _summary("c", "R3", provider="openai", model="gpt-5"),
    ]
    root = _root(_export(tree=_tree([root_node]), summaries=summaries))

    resp_stmts = root.findall(f".//{_q('respStmt')}")
    assert [_xml_attr(r, "id") for r in resp_stmts] == ["resp-1", "resp-2"]
    assert [r.find(_q("resp")).text for r in resp_stmts] == ["generated by", "generated by"]
    assert [r.find(_q("name")).text for r in resp_stmts] == [
        "deepseek/deepseek-chat",
        "openai/gpt-5",
    ]


# --- publicationStmt (P13-06) ----------------------------------------------------------------


def test_publicationstmt_p_uses_explicit_publisher_when_known() -> None:
    """Vérifie P13-06 : `publicationStmt/p` reprend le champ explicite `publisher`
    quand il est connu."""
    root = _root(_export(explicit=_explicit(publisher="Gallimard")))

    p = root.find(f".//{_q('publicationStmt')}/{_q('p')}")
    assert p.text == "Gallimard"


def test_publicationstmt_p_defaults_to_delonghi_when_publisher_is_unknown() -> None:
    """Vérifie P13-06 : à défaut de `publisher` explicite, `publicationStmt/p` vaut
    littéralement « Delonghi »."""
    root = _root(_export(explicit=_explicit()))

    p = root.find(f".//{_q('publicationStmt')}/{_q('p')}")
    assert p.text == "Delonghi"


# --- sourceDesc/biblStruct/monogr (P13-06) ---------------------------------------------------


def test_monogr_title_defaults_to_the_main_title_without_lang_attribute() -> None:
    """Vérifie P13-06 : à défaut de `original_title` explicite, `monogr/title` reprend
    le même titre que `titleStmt/title`, sans `@xml:lang`."""
    explicit = _explicit(title="Le Petit Prince")
    root = _root(_export(explicit=explicit, book=_book(main_language="fra")))

    monogr_title = root.find(
        f".//{_q('sourceDesc')}/{_q('biblStruct')}/{_q('monogr')}/{_q('title')}"
    )
    assert monogr_title.text == "Le Petit Prince"
    assert _xml_attr(monogr_title, "lang") is None


def test_monogr_title_uses_original_title_with_lang_when_it_differs() -> None:
    """Vérifie P13-06 : quand `original_title` et `original_language` sont connus et
    que cette langue diffère de `book.main_language`, `monogr/title` porte ce titre
    original et `@xml:lang` égal à la langue originale."""
    explicit = _explicit(
        title="Le Petit Prince", original_title="The Little Prince", original_language="eng"
    )
    root = _root(_export(explicit=explicit, book=_book(main_language="fra")))

    monogr_title = root.find(
        f".//{_q('sourceDesc')}/{_q('biblStruct')}/{_q('monogr')}/{_q('title')}"
    )
    assert monogr_title.text == "The Little Prince"
    assert _xml_attr(monogr_title, "lang") == "eng"


def test_monogr_title_has_no_lang_attribute_when_original_language_matches_main() -> None:
    """Vérifie P13-06 : quand `original_language` est connue mais égale à
    `book.main_language`, `monogr/title` ne porte pas `@xml:lang`."""
    explicit = _explicit(original_title="Le Petit Prince", original_language="fra")
    root = _root(_export(explicit=explicit, book=_book(main_language="fra")))

    monogr_title = root.find(
        f".//{_q('sourceDesc')}/{_q('biblStruct')}/{_q('monogr')}/{_q('title')}"
    )
    assert _xml_attr(monogr_title, "lang") is None


def test_monogr_imprint_publisher_and_date_present_when_known() -> None:
    """Vérifie P13-06 : `monogr/imprint` contient `publisher` et `date` quand les
    champs explicites `publisher` et `publication_year` sont connus."""
    explicit = _explicit(publisher="Gallimard", publication_year=1943)
    root = _root(_export(explicit=explicit))

    imprint = root.find(f".//{_q('sourceDesc')}/{_q('biblStruct')}/{_q('monogr')}/{_q('imprint')}")
    assert imprint.find(_q("publisher")).text == "Gallimard"
    assert imprint.find(_q("date")).text == "1943"


def test_monogr_imprint_publisher_and_date_absent_when_unknown() -> None:
    """Vérifie P13-06 : `monogr/imprint` ne contient ni `publisher` ni `date` quand
    ces informations sont absentes des métadonnées explicites."""
    root = _root(_export(explicit=_explicit()))

    imprint = root.find(f".//{_q('sourceDesc')}/{_q('biblStruct')}/{_q('monogr')}/{_q('imprint')}")
    assert imprint.find(_q("publisher")) is None
    assert imprint.find(_q("date")) is None


# --- profileDesc: keywords, langUsage (P13-06) -----------------------------------------------


def test_keywords_terms_are_listed_in_the_given_order() -> None:
    """Vérifie P13-06 : `profileDesc/textClass/keywords` contient un `term` par mot-clé
    de `keywords`, dans l'ordre fourni."""
    keywords = ["chat", "voyage", "désert"]
    root = _root(_export(keywords=keywords))

    terms = root.findall(f".//{_q('keywords')}/{_q('term')}")
    assert [t.text for t in terms] == keywords


def test_langusage_ident_uses_main_language_or_und() -> None:
    """Vérifie P13-06 : `profileDesc/langUsage/language/@ident` reprend
    `book.main_language`, ou `und` à défaut."""
    with_lang = _root(_export(book=_book(main_language="ara")))
    without_lang = _root(_export(book=_book(main_language=None)))

    assert with_lang.find(f".//{_q('langUsage')}/{_q('language')}").get("ident") == "ara"
    assert without_lang.find(f".//{_q('langUsage')}/{_q('language')}").get("ident") == "und"


# --- front / body / back split (P13-06) -------------------------------------------------------


def test_front_matter_preface_and_introduction_roots_go_to_front_the_rest_to_body() -> None:
    """Vérifie P13-06 : les nœuds racines de type `front_matter`, `preface` ou
    `introduction` deviennent des `div` de `text/front`, dans l'ordre et numérotés
    `@n` à partir de 1 ; les autres deviennent des `div` de `text/body`, numérotés
    séparément."""
    roots = [
        _node("f", NodeKind.FRONT_MATTER, "Front"),
        _node("p", NodeKind.PREFACE, "Preface"),
        _node("i", NodeKind.INTRODUCTION, "Intro"),
        _node("c", NodeKind.CHAPTER, "Chap"),
        _node("x", NodeKind.OTHER, "Other"),
    ]
    root = _root(_export(tree=_tree(roots)))

    front_divs = root.findall(f".//{_q('front')}/{_q('div')}")
    body_divs = root.findall(f".//{_q('body')}/{_q('div')}")
    assert [d.get("type") for d in front_divs] == ["front_matter", "preface", "introduction"]
    assert [d.get("n") for d in front_divs] == ["1", "2", "3"]
    assert [d.get("type") for d in body_divs] == ["chapter", "other"]
    assert [d.get("n") for d in body_divs] == ["1", "2"]


def test_back_is_always_empty() -> None:
    """Vérifie P13-06 : `text/back` ne contient jamais d'enfant, quel que soit l'arbre
    de structure."""
    roots = [
        _node("f", NodeKind.FRONT_MATTER, "Front"),
        _node("c", NodeKind.CHAPTER, "Chap"),
    ]
    root = _root(_export(tree=_tree(roots)))

    back = root.find(f".//{_q('back')}")
    assert list(back) == []


def test_a_childs_own_kind_does_not_move_it_out_of_its_parents_bucket() -> None:
    """Vérifie P13-06 : seuls les nœuds racines sont triés entre `front` et `body`
    selon leur `kind` ; un enfant de type `chapter` sous une racine `front_matter`
    reste imbriqué dans le `div` de cette racine, pas déplacé vers `body`."""
    child = _node("ch", NodeKind.CHAPTER, "Ch")
    root_node = _node("fm", NodeKind.FRONT_MATTER, "FM", children=[child])
    root = _root(_export(tree=_tree([root_node])))

    front_div = root.find(f".//{_q('front')}/{_q('div')}")
    assert front_div is not None
    nested = front_div.find(_q("div"))
    assert nested is not None
    assert nested.get("type") == "chapter"
    assert root.find(f".//{_q('body')}/{_q('div')}") is None


# --- div attributes and head (P13-06) ---------------------------------------------------------


def test_div_xml_id_replaces_slashes_with_dashes() -> None:
    """Vérifie P13-06 : `div/@xml:id` reprend `node.id` avec chaque `/` remplacé par
    `-`."""
    node = _node(f"{SLUG}/n01/n02", NodeKind.CHAPTER, "X")
    root = _root(_export(tree=_tree([node])))

    div = root.find(f".//{_q('body')}/{_q('div')}")
    assert _xml_attr(div, "id") == f"{SLUG}-n01-n02"


def test_div_head_present_only_when_the_nodes_title_is_non_empty() -> None:
    """Vérifie P13-06 : `div/head` est présent quand `node.title` est non vide, absent
    sinon."""
    roots = [
        _node("a", NodeKind.CHAPTER, "Chapitre Un"),
        _node("b", NodeKind.CHAPTER, ""),
    ]
    root = _root(_export(tree=_tree(roots)))

    divs = root.findall(f".//{_q('body')}/{_q('div')}")
    assert divs[0].find(_q("head")).text == "Chapitre Un"
    assert divs[1].find(_q("head")) is None


def test_nested_children_are_numbered_from_one_among_their_siblings() -> None:
    """Vérifie P13-06 : un nœud ayant des enfants produit un `div` imbriqué par
    enfant, numéroté `@n` à partir de 1 parmi ses propres frères."""
    children = [_node("x", NodeKind.SECTION, "X"), _node("y", NodeKind.SECTION, "Y")]
    root_node = _node("root", NodeKind.CHAPTER, "Root", children=children)
    root = _root(_export(tree=_tree([root_node])))

    outer = root.find(f".//{_q('body')}/{_q('div')}")
    nested = outer.findall(_q("div"))
    nested_struct = [d for d in nested if d.get("type") != "summary"]
    assert [d.get("n") for d in nested_struct] == ["1", "2"]
    assert [d.get("type") for d in nested_struct] == ["section", "section"]


# --- summaries (P13-07) -----------------------------------------------------------------------


def test_summary_div_wraps_the_summary_text_and_references_its_generator() -> None:
    """Vérifie P13-07 : un nœud dont l'id correspond à `Summary.target_id` reçoit un
    `div[@type=summary]` contenant un `p` égal au texte du résumé, avec `@resp`
    référençant le `respStmt` du couple `(provider, model)` de ce résumé."""
    node = _node("a", NodeKind.CHAPTER, "A")
    summary = _summary("a", "Un résumé.", provider="deepseek", model="deepseek-chat")
    root = _root(_export(tree=_tree([node]), summaries=[summary]))

    div = root.find(f".//{_q('body')}/{_q('div')}")
    summary_div = div.find(f"{_q('div')}[@type='summary']")
    assert summary_div is not None
    assert summary_div.get("resp") == "#resp-1"
    assert summary_div.find(_q("p")).text == "Un résumé."


def test_node_without_a_matching_summary_has_no_summary_div() -> None:
    """Vérifie P13-07 : un nœud sans `Summary` correspondant (aucun `target_id` égal
    à son id) n'a aucun `div[@type=summary]`."""
    node = _node("a", NodeKind.CHAPTER, "A")
    other_summary = _summary("b", "Résumé d'un autre nœud.")
    root = _root(_export(tree=_tree([node]), summaries=[other_summary]))

    div = root.find(f".//{_q('body')}/{_q('div')}")
    assert div.find(f"{_q('div')}[@type='summary']") is None


def test_internal_node_with_its_own_summary_puts_summary_div_before_child_divs() -> None:
    """Vérifie P13-06/P13-07 : un nœud interne (avec enfants) qui a lui-même un
    `Summary` reçoit son `div[@type=summary]` avant les `div` enfants, pas après ni
    mêlé à eux — l'ordre `head?`, `summaryDiv?`, puis les enfants (schéma RelaxNG)."""
    children = [_node("x", NodeKind.SECTION, "X"), _node("y", NodeKind.SECTION, "Y")]
    root_node = _node("root", NodeKind.CHAPTER, "Root", children=children)
    summary = _summary("root", "Résumé du chapitre entier.")
    xml_bytes = _export(tree=_tree([root_node]), summaries=[summary])
    root = _root(xml_bytes)

    outer = root.find(f".//{_q('body')}/{_q('div')}")
    child_tags = [
        (child.get("type"), child.get("n")) for child in list(outer) if child.tag == _q("div")
    ]
    assert child_tags == [("summary", None), ("section", "1"), ("section", "2")]
    assert (
        outer.find(f"{_q('div')}[@type='summary']/{_q('p')}").text == "Résumé du chapitre entier."
    )
    assert validate_tei(xml_bytes) == []


# --- leaf content from docling blocks: pb, p, note, figure, table (P13-06) ------------------


def test_leaf_content_inserts_pb_on_page_change_and_suppresses_title_block_content() -> None:
    """Vérifie P13-06 : un bloc feuille produit `pb` à chaque changement de page (y
    compris avant le premier bloc), `p` pour un paragraphe ; un bloc `title` ne
    produit aucun contenu propre mais participe au calcul des changements de page."""
    bbox = _bbox()
    page1 = ExtractedPage(
        index=1,
        blocks=[
            ExtractedBlock(type=BlockType.TITLE, text="Chap Title", page=1, bbox=bbox),
            ExtractedBlock(type=BlockType.PARAGRAPH, text="First para.", page=1, bbox=bbox),
        ],
        engine="text_layer",
        confidence=1.0,
    )
    page2 = ExtractedPage(
        index=2,
        blocks=[ExtractedBlock(type=BlockType.PARAGRAPH, text="Second para.", page=2, bbox=bbox)],
        engine="text_layer",
        confidence=1.0,
    )
    docling = _docling([page1, page2])
    spans = document_block_spans(docling.pages)
    node = _node(
        "leaf",
        NodeKind.CHAPTER,
        title="Chap Title",
        char_start=spans[0].char_start,
        char_end=spans[-1].char_end,
    )
    root = _root(_export(tree=_tree([node]), docling=docling))

    div = root.find(f".//{_q('body')}/{_q('div')}")
    tags = [etree.QName(c).localname for c in div]
    assert tags == ["head", "pb", "p", "pb", "p"]
    pbs = div.findall(_q("pb"))
    assert [pb.get("n") for pb in pbs] == ["1", "2"]
    assert [pb.get("facs") for pb in pbs] == ["#p0001", "#p0002"]
    ps = div.findall(_q("p"))
    assert [p.text for p in ps] == ["First para.", "Second para."]


def test_a_title_only_leaf_still_emits_a_pb_for_its_page() -> None:
    """Vérifie P13-06 : même quand le seul bloc d'un nœud feuille est un `title` (sans
    contenu propre), un `pb` est émis pour sa page."""
    bbox = _bbox()
    page = ExtractedPage(
        index=1,
        blocks=[ExtractedBlock(type=BlockType.TITLE, text="Chap Title", page=1, bbox=bbox)],
        engine="text_layer",
        confidence=1.0,
    )
    docling = _docling([page])
    spans = document_block_spans(docling.pages)
    node = _node(
        "leaf",
        NodeKind.CHAPTER,
        title="Chap Title",
        char_start=spans[0].char_start,
        char_end=spans[-1].char_end,
    )
    root = _root(_export(tree=_tree([node]), docling=docling))

    div = root.find(f".//{_q('body')}/{_q('div')}")
    tags = [etree.QName(c).localname for c in div]
    assert tags == ["head", "pb"]
    assert div.find(_q("pb")).get("n") == "1"
    assert div.find(_q("p")) is None


def test_pb_page_is_resolved_through_a_covering_offset_segment() -> None:
    """Vérifie P13-06 : `pb/@n` est la page imprimée résolue via `book.page_offsets`
    (page PDF moins le décalage du segment qui la couvre) ; `pb/@facs` reste la page
    PDF brute."""
    bbox = _bbox()
    page = ExtractedPage(
        index=3,
        blocks=[ExtractedBlock(type=BlockType.PARAGRAPH, text="Texte.", page=3, bbox=bbox)],
        engine="text_layer",
        confidence=1.0,
    )
    docling = _docling([page])
    spans = document_block_spans(docling.pages)
    node = _node(
        "leaf", NodeKind.CHAPTER, char_start=spans[0].char_start, char_end=spans[0].char_end
    )
    book = _book(
        page_offsets=[
            OffsetSegment(system=NumberingSystem.ROMAN, from_pdf_page=1, to_pdf_page=5, offset=2)
        ]
    )
    root = _root(_export(tree=_tree([node]), docling=docling, book=book))

    pb = root.find(f".//{_q('body')}/{_q('div')}/{_q('pb')}")
    assert pb.get("n") == "1"
    assert pb.get("facs") == "#p0003"


def test_pb_page_falls_back_to_the_raw_pdf_page_when_no_segment_covers_it() -> None:
    """Vérifie P13-06 : quand aucun `OffsetSegment` ne couvre la page PDF d'un bloc,
    `pb/@n` reprend la page PDF brute."""
    bbox = _bbox()
    page = ExtractedPage(
        index=3,
        blocks=[ExtractedBlock(type=BlockType.PARAGRAPH, text="Texte.", page=3, bbox=bbox)],
        engine="text_layer",
        confidence=1.0,
    )
    docling = _docling([page])
    spans = document_block_spans(docling.pages)
    node = _node(
        "leaf", NodeKind.CHAPTER, char_start=spans[0].char_start, char_end=spans[0].char_end
    )
    book = _book(
        page_offsets=[
            OffsetSegment(system=NumberingSystem.ROMAN, from_pdf_page=10, to_pdf_page=20, offset=5)
        ]
    )
    root = _root(_export(tree=_tree([node]), docling=docling, book=book))

    pb = root.find(f".//{_q('body')}/{_q('div')}/{_q('pb')}")
    assert pb.get("n") == "3"
    assert pb.get("facs") == "#p0003"


def test_table_block_produces_a_table_with_a_single_cell() -> None:
    """Vérifie P13-06 : un bloc `table` produit `table/row/cell`, le texte du bloc
    dans une unique `cell`."""
    bbox = _bbox()
    page = ExtractedPage(
        index=1,
        blocks=[ExtractedBlock(type=BlockType.TABLE, text="A | B", page=1, bbox=bbox)],
        engine="text_layer",
        confidence=1.0,
    )
    docling = _docling([page])
    spans = document_block_spans(docling.pages)
    node = _node(
        "leaf", NodeKind.CHAPTER, char_start=spans[0].char_start, char_end=spans[0].char_end
    )
    root = _root(_export(tree=_tree([node]), docling=docling))

    table = root.find(f".//{_q('body')}/{_q('div')}/{_q('table')}")
    row = table.find(_q("row"))
    cell = row.find(_q("cell"))
    assert cell.text == "A | B"


def test_footnote_block_produces_a_note_with_footnote_type() -> None:
    """Vérifie P13-06 : un bloc `footnote` produit `note[@type=footnote]` avec le
    texte du bloc."""
    bbox = _bbox()
    page = ExtractedPage(
        index=1,
        blocks=[ExtractedBlock(type=BlockType.FOOTNOTE, text="1. Note.", page=1, bbox=bbox)],
        engine="text_layer",
        confidence=1.0,
    )
    docling = _docling([page])
    spans = document_block_spans(docling.pages)
    node = _node(
        "leaf", NodeKind.CHAPTER, char_start=spans[0].char_start, char_end=spans[0].char_end
    )
    root = _root(_export(tree=_tree([node]), docling=docling))

    note = root.find(f".//{_q('body')}/{_q('div')}/{_q('note')}")
    assert note.get("type") == "footnote"
    assert note.text == "1. Note."


def test_figure_and_image_blocks_produce_figure_figdesc() -> None:
    """Vérifie P13-06 : un bloc `figure` ou `image` produit `figure/figDesc` avec le
    texte du bloc."""
    bbox = _bbox()
    page = ExtractedPage(
        index=1,
        blocks=[
            ExtractedBlock(type=BlockType.FIGURE, text="Une figure.", page=1, bbox=bbox),
            ExtractedBlock(type=BlockType.IMAGE, text="Une image.", page=1, bbox=bbox),
        ],
        engine="text_layer",
        confidence=1.0,
    )
    docling = _docling([page])
    spans = document_block_spans(docling.pages)
    node = _node(
        "leaf", NodeKind.CHAPTER, char_start=spans[0].char_start, char_end=spans[-1].char_end
    )
    root = _root(_export(tree=_tree([node]), docling=docling))

    figures = root.findall(f".//{_q('body')}/{_q('div')}/{_q('figure')}")
    descs = [f.find(_q("figDesc")).text for f in figures]
    assert descs == ["Une figure.", "Une image."]


def test_list_and_caption_blocks_produce_p_like_a_paragraph() -> None:
    """Vérifie P13-06 : un bloc `list` ou `caption`, comme tout type non spécialement
    traité, produit un `p`."""
    bbox = _bbox()
    page = ExtractedPage(
        index=1,
        blocks=[
            ExtractedBlock(type=BlockType.LIST, text="Un.\nDeux.", page=1, bbox=bbox),
            ExtractedBlock(type=BlockType.CAPTION, text="Légende.", page=1, bbox=bbox),
        ],
        engine="text_layer",
        confidence=1.0,
    )
    docling = _docling([page])
    spans = document_block_spans(docling.pages)
    node = _node(
        "leaf", NodeKind.CHAPTER, char_start=spans[0].char_start, char_end=spans[-1].char_end
    )
    root = _root(_export(tree=_tree([node]), docling=docling))

    ps = root.findall(f".//{_q('body')}/{_q('div')}/{_q('p')}")
    assert [p.text for p in ps] == ["Un.\nDeux.", "Légende."]


# --- validate_tei and SCHEMA_PATH (P13-05) ----------------------------------------------------


def test_validate_tei_accepts_a_document_produced_by_export_tei() -> None:
    """Vérifie P13-05 : un document TEI complet produit par `export_tei` (en-tête,
    `front`/`body`, résumé, pagination) valide contre `schemas/tei/delonghi.rng`."""
    bbox = _bbox()
    page = ExtractedPage(
        index=1,
        blocks=[ExtractedBlock(type=BlockType.PARAGRAPH, text="Texte.", page=1, bbox=bbox)],
        engine="text_layer",
        confidence=1.0,
    )
    docling = _docling([page])
    spans = document_block_spans(docling.pages)
    leaf = _node(
        "a", NodeKind.CHAPTER, "A", char_start=spans[0].char_start, char_end=spans[0].char_end
    )
    front = _node("f", NodeKind.FRONT_MATTER, "Avant-propos")
    explicit = _explicit(
        title="Le Petit Prince",
        authors=["Antoine de Saint-Exupéry"],
        publisher="Gallimard",
        publication_year=1943,
        original_title="The Little Prince",
        original_language="eng",
    )
    xml_bytes = export_tei(
        _book(main_language="fra"),
        explicit,
        _tree([front, leaf]),
        docling,
        [_summary("a", "Un résumé.")],
        ["kw1", "kw2"],
    )

    assert validate_tei(xml_bytes) == []


def test_validate_tei_rejects_a_structurally_invalid_document() -> None:
    """Vérifie P13-05 : un document TEI dépourvu d'un élément requis (ici
    `teiHeader`) ne valide pas et `validate_tei` renvoie une liste non vide de
    messages d'erreur."""
    invalid = (
        b'<?xml version="1.0" encoding="UTF-8"?>'
        b'<TEI xmlns="http://www.tei-c.org/ns/1.0" xml:lang="und">'
        b"<text><front/><body/><back/></text>"
        b"</TEI>"
    )

    errors = validate_tei(invalid)

    assert errors != []
    assert all(isinstance(e, str) for e in errors)


def test_schema_path_points_to_the_repositorys_relaxng_schema() -> None:
    """Vérifie P13-05 : `SCHEMA_PATH` pointe vers le fichier `schemas/tei/delonghi.rng`
    réellement présent dans le dépôt."""
    assert SCHEMA_PATH.name == "delonghi.rng"
    assert SCHEMA_PATH.parent.name == "tei"
    assert SCHEMA_PATH.is_file()
    assert Path(__file__).resolve().parents[3] / "schemas" / "tei" / "delonghi.rng" == SCHEMA_PATH
