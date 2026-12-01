"""Tests de l'étape P6 — vérification de la TDM : recherche approximative, segments de
décalage, contrôle par les numéros imprimés, statuts (P6-01, P6-02, P6-04 à P6-07, P6-10).

Conventions retenues pour ces tests, l'exigence P6-06 ne précisant pas les règles
distinguant les quatre statuts :
- `verified` : décalage nul (`pdf_page == declared_page_value`) et correspondance
  atteignant `fuzzy_threshold`.
- `shifted` : décalage non nul, correspondance atteignant `fuzzy_threshold`.
- `fuzzy` : une correspondance est retenue (score au-dessus d'un plancher de bruit,
  50, écartant une similarité purement textuelle fortuite entre deux titres sans rapport)
  mais n'atteint pas `fuzzy_threshold`, même après recherche étendue à tout le document.
- `missing` : rien n'atteint ce plancher nulle part dans le document (vérifié
  empiriquement : `token_set_ratio` entre deux titres réellement sans rapport reste
  sous 50, loin des correspondances `fuzzy` construites dans ces tests) ;
  `pdf_page`, `match_score` et `matched_text` valent alors `None`.

Ces tests décrivent le comportement attendu de `TocVerifyStep`
(`delonghi.core.steps.p6_toc_verify`), module qui n'existe pas encore : ils doivent
échouer à l'import tant qu'il n'est pas écrit.
"""

from __future__ import annotations

from delonghi.core import paths
from delonghi.core.artifacts import read_model, write_json, write_jsonl
from delonghi.core.config import load_config
from delonghi.core.container import Ports, build_ports
from delonghi.core.models import (
    Book,
    DocumentKind,
    ExtractedBlock,
    ExtractedPage,
    NumberingSystem,
    PageText,
    Provenance,
    StepStatus,
    TocDraftResult,
    TocEntry,
    TocEntryStatus,
    VerifiedToc,
)
from delonghi.core.models.extraction import BlockType, BoundingBox, DoclingExtraction
from delonghi.core.steps.base import StepContext
from delonghi.core.steps.p6_toc_verify import TocVerifyStep
from tests.fakes import fake_registry

SLUG = "le-petit-prince-a71c0e94"
BOX = BoundingBox(left=0.1, top=0.3, right=0.9, bottom=0.6)


def _entry(
    num: int,
    title: str,
    *,
    level: int = 1,
    system: NumberingSystem = NumberingSystem.ARABIC,
    value: int | None = None,
    raw: str | None = None,
) -> TocEntry:
    return TocEntry(
        id=f"t{num:03d}",
        title=title,
        level=level,
        declared_page_raw=raw if raw is not None else (str(value) if value is not None else None),
        declared_page_system=system,
        declared_page_value=value,
        source=Provenance.EXTRACTED,
    )


def _title_page(index: int, text: str) -> ExtractedPage:
    block = ExtractedBlock(type=BlockType.TITLE, level=1, text=text, page=index, bbox=BOX)
    return ExtractedPage(index=index, blocks=[block], engine="text_layer", confidence=1.0)


def _body_page(index: int, text: str) -> ExtractedPage:
    block = ExtractedBlock(type=BlockType.PARAGRAPH, text=text, page=index, bbox=BOX)
    return ExtractedPage(index=index, blocks=[block], engine="text_layer", confidence=1.0)


def _page_text(
    index: int,
    text: str,
    *,
    printed_raw: str | None = None,
    printed_system: NumberingSystem = NumberingSystem.NONE,
    printed_value: int | None = None,
) -> PageText:
    return PageText(
        index=index,
        text=text,
        engine="text_layer",
        confidence=1.0,
        printed_page_raw=printed_raw,
        printed_page_system=printed_system,
        printed_page_value=printed_value,
    )


def _setup(
    entries: list[TocEntry],
    docling_pages: list[ExtractedPage],
    page_texts: list[PageText],
    *,
    kind: DocumentKind = DocumentKind.BOOK,
    skip_input_artifacts: bool = False,
) -> tuple[StepContext, Ports]:
    registry = fake_registry()
    config = load_config()
    ports = build_ports(config, registry)
    ports.state_store.save_book(
        Book(
            slug=SLUG, sha256="a" * 64, original_filename="x.pdf", owner_id="u1", document_kind=kind
        )
    )
    if not skip_input_artifacts:
        draft = TocDraftResult(slug=SLUG, version=1, strategy="textual", entries=entries)
        write_json(ports.storage, paths.step_file(SLUG, 1, "P4", "draft.json"), draft)
        docling = DoclingExtraction(slug=SLUG, version=1, pages=docling_pages)
        write_json(ports.storage, paths.step_file(SLUG, 1, "P5", "docling.json"), docling)
        write_jsonl(ports.storage, paths.step_file(SLUG, 1, "P5", "pages.jsonl"), page_texts)
    ctx = StepContext(slug=SLUG, version=1, step_id="P6", config=config, ports=ports, prompts=None)
    return ctx, ports


def _verified(ports: Ports) -> VerifiedToc:
    path = paths.step_file(SLUG, 1, "P6", "verified.json")
    return read_model(ports.storage, path, VerifiedToc)


# --- P6-01, P6-02 : recherche approximative --------------------------------------------------


def test_falls_back_from_titles_to_page_text() -> None:
    """Vérifie P6-01 : un titre non détecté par Docling mais présent dans le texte d'une page
    (repli) est tout de même retrouvé."""
    entries = [_entry(1, "Les saisons", value=10)]
    docling_pages = [_body_page(i, f"Corps neutre de la page {i}.") for i in range(1, 15)]
    page_texts = [_page_text(i, f"Corps neutre de la page {i}.") for i in range(1, 15)]
    page_texts[9] = _page_text(10, "Chapitre : Les saisons et leurs variations.")
    ctx, ports = _setup(entries, docling_pages, page_texts)

    TocVerifyStep().run(ctx)

    [entry] = _verified(ports).entries
    assert entry.pdf_page == 10
    assert entry.matched_text is not None and "Les saisons" in entry.matched_text
    assert entry.status is not TocEntryStatus.MISSING


def test_window_search_extends_to_the_whole_document_below_threshold() -> None:
    """Vérifie P6-02 : si rien n'atteint `fuzzy_threshold` dans la fenêtre de ±3 pages
    autour de la page attendue, la recherche s'étend à tout le document."""
    entries = [_entry(1, "Une histoire lointaine", value=5)]
    docling_pages = [_title_page(i, f"Chapitre sans rapport {i}") for i in range(2, 9)]
    docling_pages += [_body_page(i, f"Corps neutre de la page {i}.") for i in range(9, 50)]
    docling_pages.append(_title_page(50, "Une histoire lointaine"))
    page_texts = [_page_text(i, f"Corps neutre de la page {i}.") for i in range(1, 51)]
    ctx, ports = _setup(entries, docling_pages, page_texts)

    TocVerifyStep().run(ctx)

    [entry] = _verified(ports).entries
    assert entry.pdf_page == 50
    assert entry.match_score is not None and entry.match_score >= 85
    assert entry.matched_text == "Une histoire lointaine"


# --- P6-04 : segments de décalage ------------------------------------------------------------


def test_persistent_offset_change_creates_a_new_segment() -> None:
    """Vérifie P6-04 : un changement de décalage persistant sur au moins deux entrées
    consécutives est interprété comme une rupture de segment."""
    entries = [
        _entry(1, "Chapitre un", value=10),
        _entry(2, "Chapitre deux", value=20),
        _entry(3, "Chapitre trois", value=30),
        _entry(4, "Chapitre quatre", value=40),
        _entry(5, "Chapitre cinq", value=50),
        _entry(6, "Chapitre six", value=60),
    ]
    placements = {
        12: "Chapitre un",
        22: "Chapitre deux",
        32: "Chapitre trois",
        42: "Chapitre quatre",
    }
    placements |= {55: "Chapitre cinq", 65: "Chapitre six"}
    docling_pages = [_title_page(page, text) for page, text in placements.items()]
    page_texts = [_page_text(p, text) for p, text in placements.items()]
    ctx, ports = _setup(entries, docling_pages, page_texts)

    TocVerifyStep().run(ctx)

    result = _verified(ports).entries
    offsets = [e.pdf_page - e.declared_page_value for e in result]  # type: ignore[operator]
    assert offsets == [2, 2, 2, 2, 5, 5]
    assert all(e.status is TocEntryStatus.SHIFTED for e in result)


def test_isolated_offset_deviation_does_not_break_the_surrounding_segment() -> None:
    """Vérifie P6-04 : un écart de décalage isolé, au milieu d'un segment par ailleurs
    constant, ne crée pas de nouveau segment : les entrées suivantes restent résolues selon
    le décalage du segment environnant, et non selon l'écart isolé."""
    entries = [
        _entry(1, "Chapitre un", value=10),
        _entry(2, "Chapitre deux", value=20),
        _entry(3, "Chapitre trois", value=30),
        _entry(4, "Chapitre quatre", value=40),
        _entry(5, "Chapitre cinq", value=50),
    ]
    docling_pages = [
        _title_page(12, "Chapitre un"),
        _title_page(22, "Chapitre deux"),
        _title_page(43, "Chapitre trois"),  # isolated jump: offset 13, a single-entry anomaly
        _title_page(42, "Chapitre quatre"),  # the genuine match, close to the stable offset (2)
        _title_page(53, "Chapitre quatre bis"),  # decoy: only found if wrongly anchored on the
        # anomaly's offset (13), since 40 + 13 = 53 sits in its search window
        _title_page(52, "Chapitre cinq"),
    ]
    page_texts = [
        _page_text(p, t)
        for p, t in (
            (12, "Chapitre un"),
            (22, "Chapitre deux"),
            (43, "Chapitre trois"),
            (42, "Chapitre quatre"),
            (53, "Chapitre quatre bis"),
            (52, "Chapitre cinq"),
        )
    ]
    ctx, ports = _setup(entries, docling_pages, page_texts)

    TocVerifyStep().run(ctx)

    [_, _, _, fourth, fifth] = _verified(ports).entries
    assert fourth.pdf_page == 42
    assert fourth.matched_text == "Chapitre quatre"
    assert fifth.pdf_page == 52


# --- P6-05 : contrôle par les numéros imprimés -----------------------------------------------


def test_printed_page_number_corrects_a_slightly_wrong_fuzzy_match() -> None:
    """Vérifie P6-05 : les numéros de page imprimés de `pages.jsonl` corrigent une
    correspondance floue qui désigne une page légèrement fausse."""
    entries = [
        _entry(1, "Préambule", value=1),
        _entry(2, "Mise en route", value=10),
        _entry(3, "La traversée", value=20),
    ]
    docling_pages = [
        _title_page(25, "Préambule"),
        _title_page(34, "Mise en route"),
        _title_page(45, "La traversée"),  # fuzzy match lands here, one page off (P6-05 corrects it)
    ]
    page_texts = [
        _page_text(
            25, "Préambule", printed_raw="1", printed_system=NumberingSystem.ARABIC, printed_value=1
        ),
        _page_text(
            34,
            "Mise en route",
            printed_raw="10",
            printed_system=NumberingSystem.ARABIC,
            printed_value=10,
        ),
        _page_text(
            44,
            "La traversée",
            printed_raw="20",
            printed_system=NumberingSystem.ARABIC,
            printed_value=20,
        ),
        _page_text(
            45,
            "La traversée",
            printed_raw="21",
            printed_system=NumberingSystem.ARABIC,
            printed_value=21,
        ),
    ]
    ctx, ports = _setup(entries, docling_pages, page_texts)

    TocVerifyStep().run(ctx)

    *_, third = _verified(ports).entries
    assert third.pdf_page == 44
    assert third.matched_text == "La traversée"
    assert third.status in (TocEntryStatus.VERIFIED, TocEntryStatus.SHIFTED)


# --- P6-06 : les quatre statuts ---------------------------------------------------------------


def test_status_verified_and_shifted() -> None:
    """Vérifie P6-06 : statuts `verified` (décalage nul) et `shifted` (décalage non nul),
    avec `pdf_page`, `match_score` et `matched_text` renseignés dans les deux cas."""
    entries = [
        _entry(1, "Avant-propos", value=3),
        _entry(2, "Premier chapitre", value=10),
    ]
    docling_pages = [_title_page(3, "Avant-propos"), _title_page(14, "Premier chapitre")]
    page_texts = [_page_text(3, "Avant-propos"), _page_text(14, "Premier chapitre")]
    ctx, ports = _setup(entries, docling_pages, page_texts)

    TocVerifyStep().run(ctx)

    first, second = _verified(ports).entries
    assert (first.status, first.pdf_page) == (TocEntryStatus.VERIFIED, 3)
    assert (second.status, second.pdf_page) == (TocEntryStatus.SHIFTED, 14)
    for entry in (first, second):
        assert entry.match_score is not None and entry.match_score >= 85
        assert entry.matched_text is not None


def test_status_fuzzy_for_a_weak_match_below_the_threshold() -> None:
    """Vérifie P6-06 : une meilleure correspondance trouvée mais n'atteignant pas
    `fuzzy_threshold`, même sur tout le document, donne le statut `fuzzy`."""
    entries = [_entry(1, "Les tortues marines", value=5)]
    docling_pages = [_title_page(i, f"Sujet neutre numéro {i}") for i in range(1, 10)]
    docling_pages.append(_title_page(9, "Tortues et dauphins"))
    page_texts = [_page_text(i, f"Sujet neutre numéro {i}") for i in range(1, 10)]
    ctx, ports = _setup(entries, docling_pages, page_texts)

    TocVerifyStep().run(ctx)

    [entry] = _verified(ports).entries
    assert entry.status is TocEntryStatus.FUZZY
    assert entry.pdf_page is not None
    assert entry.match_score is not None and 0 < entry.match_score < 85


def test_status_missing_when_nothing_matches_anywhere() -> None:
    """Vérifie P6-06 : sans aucune correspondance significative (sous le plancher de
    bruit) dans tout le document, le statut est `missing`, avec `pdf_page`, `match_score`
    et `matched_text` à `None`."""
    entries = [_entry(1, "Xylophène interplanétaire", value=5)]
    docling_pages = [_title_page(i, "Avant-propos général") for i in range(1, 5)]
    docling_pages += [_body_page(i, "Corps commun sans rapport") for i in range(5, 10)]
    page_texts = [_page_text(i, "Corps commun sans rapport") for i in range(1, 10)]
    ctx, ports = _setup(entries, docling_pages, page_texts)

    TocVerifyStep().run(ctx)

    [entry] = _verified(ports).entries
    assert entry.status is TocEntryStatus.MISSING
    assert (entry.pdf_page, entry.match_score, entry.matched_text) == (None, None, None)


# --- P6-07 : systèmes de numérotation distincts -----------------------------------------------


def test_roman_and_arabic_segments_are_independent() -> None:
    """Vérifie P6-07 : une rupture de décalage dans le système `arabic` n'affecte pas le
    segment du système `roman` qui coexiste dans le même livre."""
    entries = [
        _entry(1, "Avant-propos", system=NumberingSystem.ROMAN, value=1, raw="i"),
        _entry(2, "Préface", system=NumberingSystem.ROMAN, value=2, raw="ii"),
        _entry(3, "Chapitre un", value=1),
        _entry(4, "Chapitre deux", value=2),
        _entry(5, "Chapitre trois", value=3),
        _entry(6, "Chapitre quatre", value=4),
    ]
    docling_pages = [
        _title_page(1, "Avant-propos"),
        _title_page(2, "Préface"),
        _title_page(10, "Chapitre un"),
        _title_page(11, "Chapitre deux"),
        _title_page(20, "Chapitre trois"),  # persistent offset change in the arabic system only
        _title_page(21, "Chapitre quatre"),
    ]
    page_texts = [
        _page_text(p, t)
        for p, t in (
            (1, "Avant-propos"),
            (2, "Préface"),
            (10, "Chapitre un"),
            (11, "Chapitre deux"),
            (20, "Chapitre trois"),
            (21, "Chapitre quatre"),
        )
    ]
    ctx, ports = _setup(entries, docling_pages, page_texts)

    TocVerifyStep().run(ctx)

    result = _verified(ports).entries
    roman = result[:2]
    arabic = result[2:]
    assert [(e.status, e.pdf_page) for e in roman] == [
        (TocEntryStatus.VERIFIED, 1),
        (TocEntryStatus.VERIFIED, 2),
    ]
    arabic_offsets = [e.pdf_page - e.declared_page_value for e in arabic]  # type: ignore[operator]
    assert arabic_offsets == [9, 9, 17, 17]


# --- Book.toc, Book.page_offsets : repris par les alertes (P6-08) et la revue (P6-09) ---------


def test_book_toc_and_page_offsets_are_seeded_from_the_verified_result() -> None:
    """Vérifie P6-08, P6-09 : l'étape écrit son résultat sur `Book.toc` et
    `Book.page_offsets` (SPEC.md §14), comme P0/P2/P3 le font pour leurs propres
    sorties — c'est sur `Book.toc` que portent ensuite l'alerte de qualité (P6-08,
    `findings_from_book`) et la révision humaine (P6-09, `SequenceRunner.revise_toc`)."""
    entries = [
        _entry(1, "Chapitre un", value=10),
        _entry(2, "Chapitre deux", value=20),
    ]
    docling_pages = [_title_page(12, "Chapitre un"), _title_page(22, "Chapitre deux")]
    page_texts = [_page_text(12, "Chapitre un"), _page_text(22, "Chapitre deux")]
    ctx, ports = _setup(entries, docling_pages, page_texts)

    TocVerifyStep().run(ctx)

    book = ports.state_store.get_book(SLUG)
    assert book is not None
    assert [e.title for e in book.toc] == ["Chapitre un", "Chapitre deux"]
    assert all(e.status is TocEntryStatus.SHIFTED for e in book.toc)
    assert [(s.from_pdf_page, s.to_pdf_page, s.offset) for s in book.page_offsets] == [(12, 22, 2)]


# --- P6-10 : document article ------------------------------------------------------------------


def test_article_is_skipped_without_reading_any_input_artifact() -> None:
    """Vérifie P6-10 : pour un document `article`, l'étape est `skipped` sans lire
    `draft.json`, `docling.json` ni `pages.jsonl` (aucun n'est même écrit dans ce test)."""
    ctx, ports = _setup([], [], [], kind=DocumentKind.ARTICLE, skip_input_artifacts=True)

    result = TocVerifyStep().run(ctx)

    assert result.status is StepStatus.SKIPPED
    assert not ports.storage.exists(paths.step_file(SLUG, 1, "P4", "draft.json"))
    assert not ports.storage.exists(paths.step_file(SLUG, 1, "P5", "docling.json"))
    assert not ports.storage.exists(paths.step_file(SLUG, 1, "P5", "pages.jsonl"))
    assert not ports.storage.exists(paths.step_file(SLUG, 1, "P6", "verified.json"))
