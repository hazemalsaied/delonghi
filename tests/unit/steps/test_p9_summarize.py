"""Tests de l'étape P9 — résumés map-reduce : map par unité, regroupement par partie,
réduction jusqu'au niveau `book`, cibles de longueur et leur plafond, cas `article`
(P9-01 à P9-09, GEN-18)."""

from __future__ import annotations

import re
import threading
import time
from datetime import UTC, datetime

import pytest

from delonghi.core import paths
from delonghi.core.artifacts import read_model, write_json
from delonghi.core.config import LengthsTokens, load_config
from delonghi.core.container import Ports, build_ports
from delonghi.core.errors import UndeterminedLanguageError
from delonghi.core.models import (
    Book,
    BoundingBox,
    DocumentKind,
    ExtractedBlock,
    ExtractedPage,
    NodeKind,
    Provenance,
    StepStatus,
    SummaryLevel,
    SummaryPlan,
    SummaryPlanResult,
    SummaryResult,
    SummaryStrategy,
    SummaryText,
    SummaryUnit,
    UnitKind,
)
from delonghi.core.models.extraction import BlockType, DoclingExtraction
from delonghi.core.models.metadata import ExplicitMetadata
from delonghi.core.models.provenance import Field
from delonghi.core.models.structure import Node, StructureTree
from delonghi.core.prompts import PromptRegistry
from delonghi.core.steps.base import StepContext
from delonghi.core.steps.p9_summarize import SummarizeStep
from delonghi.core.tokens import count_tokens
from tests.fakes import FakeLLMProvider, fake_registry

SLUG = "le-petit-prince-a71c0e94"
BOX = BoundingBox(left=0.1, top=0.3, right=0.9, bottom=0.6)
NOW = datetime(2026, 1, 1, tzinfo=UTC)
_TARGET_RE = re.compile(r"about (\d+) tokens")


def _page(index: int, text: str) -> ExtractedPage:
    block = ExtractedBlock(type=BlockType.PARAGRAPH, level=None, text=text, page=index, bbox=BOX)
    return ExtractedPage(index=index, blocks=[block], engine="text_layer", confidence=1.0)


def _node(
    node_id: str,
    title: str,
    *,
    char_start: int,
    char_end: int,
    tokens: int,
    summarizable: bool = True,
    children: list[Node] | None = None,
) -> Node:
    return Node(
        id=node_id,
        kind=NodeKind.CHAPTER,
        title=title,
        level=1,
        page_start=1,
        page_end=1,
        char_start=char_start,
        char_end=char_end,
        tokens_own=tokens,
        tokens_total=tokens,
        summarizable=summarizable,
        children=children or [],
    )


def _chain(
    specs: list[tuple[str, str, str]], *, summarizable: list[bool] | None = None
) -> tuple[list[Node], list[ExtractedPage]]:
    """Builds sibling chapter nodes and matching docling pages, one block each,
    joined by "\\n" exactly like `document_text_and_page_starts` does."""
    nodes: list[Node] = []
    pages: list[ExtractedPage] = []
    pos = 0
    for i, (node_id, title, text) in enumerate(specs):
        start = pos
        end = start + len(text)
        nodes.append(
            _node(
                node_id,
                title,
                char_start=start,
                char_end=end,
                tokens=count_tokens(text),
                summarizable=(summarizable[i] if summarizable is not None else True),
            )
        )
        pages.append(_page(i + 1, text))
        pos = end + 1
    return nodes, pages


def _field(value: object) -> Field:
    return Field(value=value, source="page:1", updated_at=NOW)


def _metadata(
    *,
    title: str = "Le Petit Prince",
    authors: str = "Antoine de Saint-Exupéry",
    language: str = "fra",
) -> ExplicitMetadata:
    return ExplicitMetadata(
        slug=SLUG,
        version=1,
        fields={
            "title": _field(title),
            "authors": _field([authors]),
            "language": _field(language),
        },
    )


def _unit(
    unit_id: str,
    nodes: list[str],
    *,
    tokens: int,
    title: str = "Unit",
    kind: UnitKind = UnitKind.NODE,
) -> SummaryUnit:
    """`tokens` must be the real sum of the covered nodes' `tokens_own`: the step takes
    it as the unit's source size for the `max_summary_ratio` cap (P9-09), not a
    recomputation from the text."""
    return SummaryUnit(
        id=unit_id, kind=kind, title=title, nodes=nodes, tokens=tokens, rationale="r"
    )


def _plan(units: list[SummaryUnit], levels: list[SummaryLevel]) -> SummaryPlan:
    return SummaryPlan(
        strategy=SummaryStrategy.CHAPTERS,
        rationale="r",
        units=units,
        levels=levels,
        source=Provenance.EXTRACTED,
    )


def _long_text(min_tokens: int) -> str:
    """A text of at least `min_tokens` tokens (cl100k_base), built without repeatedly
    tokenizing a near-final-length string."""
    text = ""
    while count_tokens(text + " mot" * 200) < min_tokens:
        text += " mot" * 200
    while count_tokens(text) < min_tokens:
        text += " mot"
    return text.strip()


_UNSET = object()


def _setup(
    roots: list[Node] | None,
    docling_pages: list[ExtractedPage],
    *,
    kind: DocumentKind = DocumentKind.BOOK,
    plan: SummaryPlan | None = None,
    concurrency: int = 1,
    lengths: dict[str, int] | None = None,
    tolerance: float = 0.2,
    ratio: float = 0.3,
    metadata: ExplicitMetadata | None = None,
    main_language: object = _UNSET,
) -> tuple[StepContext, Ports, FakeLLMProvider]:
    registry = fake_registry()
    summarize_overrides: dict[str, object] = {
        "concurrency": concurrency,
        "length_tolerance": tolerance,
        "max_summary_ratio": ratio,
    }
    if lengths is not None:
        summarize_overrides["lengths_tokens"] = lengths
    config = load_config({"steps": {"summarize": summarize_overrides}})
    ports = build_ports(config, registry)
    strong = ports.llm["strong"]
    assert isinstance(strong, FakeLLMProvider)
    meta = metadata or _metadata()
    ports.state_store.save_book(
        Book(
            slug=SLUG,
            sha256="a" * 64,
            original_filename="x.pdf",
            owner_id="u1",
            document_kind=kind,
            main_language=(
                meta.fields["language"].value if main_language is _UNSET else main_language
            ),
        )
    )
    write_json(
        ports.storage,
        paths.step_file(SLUG, 1, "P5", "docling.json"),
        DoclingExtraction(slug=SLUG, version=1, pages=docling_pages),
    )
    write_json(ports.storage, paths.step_file(SLUG, 1, "P3", "explicit.json"), meta)
    if roots is not None:
        write_json(
            ports.storage,
            paths.step_file(SLUG, 1, "P7", "tree.json"),
            StructureTree(slug=SLUG, version=1, roots=roots),
        )
    if plan is not None:
        write_json(
            ports.storage,
            paths.step_file(SLUG, 1, "P8", "plan.json"),
            SummaryPlanResult(slug=SLUG, version=1, plan=plan),
        )
    ctx = StepContext(
        slug=SLUG,
        version=1,
        step_id="P9",
        config=config,
        ports=ports,
        prompts=PromptRegistry.from_repository(),
    )
    return ctx, ports, strong  # type: ignore[return-value]


def _result(ports: Ports) -> SummaryResult:
    path = paths.step_file(SLUG, 1, "P9", "summaries.json")
    return read_model(ports.storage, path, SummaryResult)


def _user(call: object) -> str:
    return next(m.content for m in call.messages if m.role == "user")  # type: ignore[attr-defined]


def _system(call: object) -> str:
    return next(m.content for m in call.messages if m.role == "system")  # type: ignore[attr-defined]


def _target_tokens(call: object) -> int:
    match = _TARGET_RE.search(_system(call))
    assert match is not None, f"no target-length instruction found: {_system(call)!r}"
    return int(match.group(1))


def _three_node_part_scenario() -> tuple[list[Node], list[ExtractedPage], SummaryPlan]:
    """Part `part1` groups chapters `a`/`b`; chapter `c` stands outside any part."""
    (a, b, c), pages = _chain(
        [
            ("a", "Chapitre Un", "Chapitre Un contenu."),
            ("b", "Chapitre Deux", "Chapitre Deux contenu."),
            ("c", "Chapitre Trois", "Chapitre Trois contenu."),
        ]
    )
    part1 = Node(
        id="part1",
        kind=NodeKind.PART,
        title="Partie I",
        level=1,
        page_start=1,
        page_end=2,
        char_start=a.char_start,
        char_end=b.char_end,
        tokens_own=0,
        tokens_total=a.tokens_own + b.tokens_own,
        summarizable=True,
        children=[a, b],
    )
    roots = [part1, c]
    plan = _plan(
        [
            _unit("u01", ["a"], tokens=a.tokens_own, title="Chapitre Un"),
            _unit("u02", ["b"], tokens=b.tokens_own, title="Chapitre Deux"),
            _unit("u03", ["c"], tokens=c.tokens_own, title="Chapitre Trois"),
        ],
        levels=[SummaryLevel.UNIT, SummaryLevel.PART, SummaryLevel.BOOK],
    )
    return roots, pages, plan


# --- P9-01 : map, regroupement par partie, réduction jusqu'au niveau book ----------------------


def test_map_reduce_groups_units_by_part_then_reduces_to_book() -> None:
    """Vérifie P9-01 : chaque unité est résumée (map), les unités d'une même partie sont
    combinées en un résumé de partie, et le résumé de partie ainsi que les unités sans
    partie ("standalone") sont combinés en un résumé de niveau `book`."""
    roots, pages, plan = _three_node_part_scenario()
    ctx, ports, strong = _setup(roots, pages, plan=plan, concurrency=1)
    strong.script(
        [
            SummaryText(summary="RESUME_A"),
            SummaryText(summary="RESUME_B"),
            SummaryText(summary="RESUME_C"),
            SummaryText(summary="RESUME_PART1"),
            SummaryText(summary="RESUME_BOOK"),
        ]
    )

    result = SummarizeStep().run(ctx)

    assert result.status is StepStatus.DONE
    assert result.artifacts == [paths.step_file(SLUG, 1, "P9", "summaries.json")]
    summaries = _result(ports).summaries
    assert len(summaries) == 5
    by_target = {s.target_id: s for s in summaries}
    assert by_target["u01"].level is SummaryLevel.UNIT
    assert by_target["u01"].text == "RESUME_A"
    assert by_target["u02"].text == "RESUME_B"
    assert by_target["u03"].text == "RESUME_C"
    assert by_target["part1"].level is SummaryLevel.PART
    assert by_target["part1"].text == "RESUME_PART1"
    assert by_target["book"].level is SummaryLevel.BOOK
    assert by_target["book"].text == "RESUME_BOOK"

    # The part reduce call (4th, with `concurrency=1` units are submitted in plan order)
    # combines exactly the two children of `part1`, not the standalone unit `u03`.
    part_call = strong.calls[3]
    assert "RESUME_A" in _user(part_call)
    assert "RESUME_B" in _user(part_call)
    assert "RESUME_C" not in _user(part_call)

    # The book reduce call combines the part summary and the standalone unit's summary,
    # not the raw unit summaries already folded into the part summary.
    book_call = strong.calls[4]
    assert "RESUME_PART1" in _user(book_call)
    assert "RESUME_C" in _user(book_call)
    assert "RESUME_A" not in _user(book_call)
    assert "RESUME_B" not in _user(book_call)


def test_map_reduce_without_part_combines_units_directly_into_book() -> None:
    """Vérifie P9-01 : sans niveau `part` dans le plan, le résumé `book` combine
    directement les résumés des unités, dans l'ordre de `plan.units`."""
    (a, b), pages = _chain(
        [
            ("a", "Chapitre Un", "Chapitre Un contenu."),
            ("b", "Chapitre Deux", "Chapitre Deux contenu."),
        ]
    )
    plan = _plan(
        [
            _unit("u01", ["a"], tokens=a.tokens_own, title="Chapitre Un"),
            _unit("u02", ["b"], tokens=b.tokens_own, title="Chapitre Deux"),
        ],
        levels=[SummaryLevel.UNIT, SummaryLevel.BOOK],
    )
    ctx, ports, strong = _setup([a, b], pages, plan=plan, concurrency=1)
    strong.script(
        [
            SummaryText(summary="RESUME_A"),
            SummaryText(summary="RESUME_B"),
            SummaryText(summary="RESUME_BOOK"),
        ]
    )

    SummarizeStep().run(ctx)

    summaries = _result(ports).summaries
    levels = {s.level for s in summaries}
    assert levels == {SummaryLevel.UNIT, SummaryLevel.BOOK}
    book_call = strong.calls[2]
    assert "RESUME_A" in _user(book_call)
    assert "RESUME_B" in _user(book_call)


# --- P9-02 : concurrence --------------------------------------------------------------------------


def test_all_unit_summaries_present_under_concurrency() -> None:
    """Vérifie P9-02 : avec une concurrence configurée à plus d'un appel simultané, tous
    les résumés d'unités attendus sont produits, quel que soit l'ordre réel d'exécution
    des appels map."""
    specs = [(f"u{i}", f"Chapitre {i}", f"Chapitre {i} contenu.") for i in range(4)]
    nodes, pages = _chain(specs)
    plan = _plan(
        [
            _unit(f"unit{i:02d}", [f"u{i}"], tokens=nodes[i].tokens_own, title=f"Chapitre {i}")
            for i in range(4)
        ],
        levels=[SummaryLevel.UNIT, SummaryLevel.BOOK],
    )
    ctx, ports, strong = _setup(nodes, pages, plan=plan, concurrency=2)
    assert ctx.config.steps.summarize.concurrency == 2
    strong.script([SummaryText(summary="x") for _ in range(5)])

    SummarizeStep().run(ctx)

    summaries = _result(ports).summaries
    unit_target_ids = {s.target_id for s in summaries if s.level is SummaryLevel.UNIT}
    assert unit_target_ids == {f"unit{i:02d}" for i in range(4)}
    assert any(s.level is SummaryLevel.BOOK for s in summaries)


# --- P9-03, GEN-18 : langue des résumés ------------------------------------------------------------


def test_summary_language_is_the_document_main_language() -> None:
    """Vérifie P9-03, GEN-18 : la langue du résumé produit est la langue principale du
    document, et une consigne de langue figure dans le prompt."""
    (a,), pages = _chain([("a", "Chapitre Un", "Chapitre Un contenu.")])
    plan = _plan(
        [_unit("u01", ["a"], tokens=a.tokens_own)], levels=[SummaryLevel.UNIT, SummaryLevel.BOOK]
    )
    ctx, ports, strong = _setup(
        [a], pages, plan=plan, concurrency=1, metadata=_metadata(language="ara")
    )
    strong.script([SummaryText(summary="x"), SummaryText(summary="y")])

    SummarizeStep().run(ctx)

    summaries = _result(ports).summaries
    assert {s.language for s in summaries} == {"ara"}
    map_call = strong.calls[0]
    assert "the language of the" in _system(map_call)


# --- P9-04 : préfixe commun -----------------------------------------------------------------------


def test_common_prefix_is_identical_across_map_calls() -> None:
    """Vérifie P9-04 : le préfixe commun (titre, auteurs, plan du sommaire) placé en
    tête de chaque appel map est identique pour toutes les unités d'un même document."""
    (a, b), pages = _chain(
        [
            ("a", "Chapitre Un", "Chapitre Un contenu."),
            ("b", "Chapitre Deux", "Chapitre Deux contenu."),
        ]
    )
    plan = _plan(
        [
            _unit("u01", ["a"], tokens=a.tokens_own, title="Chapitre Un"),
            _unit("u02", ["b"], tokens=b.tokens_own, title="Chapitre Deux"),
        ],
        levels=[SummaryLevel.UNIT, SummaryLevel.BOOK],
    )
    ctx, _ports, strong = _setup([a, b], pages, plan=plan, concurrency=1)
    strong.script(
        [
            SummaryText(summary="RESUME_A"),
            SummaryText(summary="RESUME_B"),
            SummaryText(summary="RESUME_BOOK"),
        ]
    )

    SummarizeStep().run(ctx)

    map_calls = [c for c in strong.calls if "Unit to summarize:" in _user(c)]
    assert len(map_calls) == 2
    prefixes = [_user(c).split("Unit to summarize:")[0] for c in map_calls]
    assert prefixes[0] == prefixes[1]
    assert prefixes[0].strip() != ""
    assert "Le Petit Prince" in prefixes[0]
    assert "Chapitre Un" in prefixes[0] and "Chapitre Deux" in prefixes[0]


# --- P9-05, GEN-17 : champs du résumé ---------------------------------------------------------------


def test_summary_carries_the_required_fields_and_generated_by() -> None:
    """Vérifie P9-05, GEN-17 : chaque résumé comporte `id`, `target_id`, `level`,
    `language`, `text`, et `generated_by` toujours renseigné."""
    (a,), pages = _chain([("a", "Chapitre Un", "Chapitre Un contenu.")])
    plan = _plan(
        [_unit("u01", ["a"], tokens=a.tokens_own, title="Chapitre Un")],
        levels=[SummaryLevel.UNIT, SummaryLevel.BOOK],
    )
    ctx, ports, strong = _setup([a], pages, plan=plan, concurrency=1)
    strong.script([SummaryText(summary="RESUME_A"), SummaryText(summary="RESUME_BOOK")])

    SummarizeStep().run(ctx)

    summaries = _result(ports).summaries
    assert len(summaries) == 2
    for s in summaries:
        assert s.id
        assert s.target_id
        assert s.level in (SummaryLevel.UNIT, SummaryLevel.BOOK)
        assert s.language == "fra"
        assert s.text
        assert s.generated_by is not None
        assert s.generated_by.provider
        assert s.generated_by.model
        assert s.generated_by.prompt_version


# --- P9-06 : cibles de longueur par niveau, en tokens, configurables ----------------------------


def test_default_lengths_tokens_match_spec_defaults() -> None:
    """Vérifie P9-06 : les valeurs par défaut des cibles de longueur sont 1500 tokens
    pour une unité, 2000 pour une partie, 2500 pour le résumé général, avec une
    tolérance par défaut de 20 %."""
    settings = load_config().steps.summarize
    assert settings.lengths_tokens == LengthsTokens(unit=1500, part=2000, book=2500)
    assert settings.length_tolerance == 0.2


def test_configured_target_tokens_are_forwarded_to_each_level_prompt() -> None:
    """Vérifie P9-06 : les cibles de longueur configurées par niveau (unité, partie,
    résumé général) sont transmises aux prompts correspondants."""
    (a, b, c), pages = _chain(
        [
            ("a", "Chapitre Un", _long_text(300)),
            ("b", "Chapitre Deux", _long_text(300)),
            ("c", "Chapitre Trois", _long_text(300)),
        ]
    )
    part1 = Node(
        id="part1",
        kind=NodeKind.PART,
        title="Partie I",
        level=1,
        page_start=1,
        page_end=2,
        char_start=a.char_start,
        char_end=b.char_end,
        tokens_own=0,
        tokens_total=a.tokens_own + b.tokens_own,
        summarizable=True,
        children=[a, b],
    )
    roots = [part1, c]
    plan = _plan(
        [
            _unit("u01", ["a"], tokens=a.tokens_own, title="Chapitre Un"),
            _unit("u02", ["b"], tokens=b.tokens_own, title="Chapitre Deux"),
            _unit("u03", ["c"], tokens=c.tokens_own, title="Chapitre Trois"),
        ],
        levels=[SummaryLevel.UNIT, SummaryLevel.PART, SummaryLevel.BOOK],
    )
    ctx, _ports, strong = _setup(
        roots, pages, plan=plan, concurrency=1, lengths={"unit": 50, "part": 70, "book": 90}
    )
    strong.script(
        [
            SummaryText(summary=_long_text(300)),
            SummaryText(summary=_long_text(300)),
            SummaryText(summary=_long_text(300)),
            SummaryText(summary=_long_text(300)),
            SummaryText(summary=_long_text(300)),
        ]
    )

    SummarizeStep().run(ctx)

    assert _target_tokens(strong.calls[0]) == 50
    assert _target_tokens(strong.calls[1]) == 50
    assert _target_tokens(strong.calls[2]) == 50
    assert _target_tokens(strong.calls[3]) == 70
    assert _target_tokens(strong.calls[4]) == 90


def test_length_tolerance_violation_is_not_enforced() -> None:
    """Vérifie P9-06 : un résumé dont la longueur dépasse la tolérance de ±20 % n'est
    ni corrigé ni rejeté ; l'étape se termine normalement (la tolérance n'est que
    journalisée)."""
    (a,), pages = _chain([("a", "Chapitre Un", _long_text(400))])
    plan = _plan(
        [_unit("u01", ["a"], tokens=a.tokens_own, title="Chapitre Un")],
        levels=[SummaryLevel.UNIT, SummaryLevel.BOOK],
    )
    ctx, ports, strong = _setup(
        [a],
        pages,
        plan=plan,
        concurrency=1,
        lengths={"unit": 50, "part": 70, "book": 90},
        tolerance=0.2,
    )
    too_long = _long_text(500)
    strong.script([SummaryText(summary=too_long), SummaryText(summary="RESUME_BOOK")])

    result = SummarizeStep().run(ctx)

    assert result.status is StepStatus.DONE
    summaries = _result(ports).summaries
    unit_summary = next(s for s in summaries if s.level is SummaryLevel.UNIT)
    assert count_tokens(unit_summary.text) > 50 * 1.2


# --- P9-07 : exclusion des nœuds non résumables -------------------------------------------------


def test_non_summarizable_node_text_never_reaches_a_prompt() -> None:
    """Vérifie P9-07 : le texte d'un nœud marqué `summarizable: false` n'apparaît dans
    aucun appel au modèle, même s'il figure dans le texte intégral du document."""
    (a, b), pages = _chain(
        [
            ("a", "Chapitre Un", "Texte visible."),
            ("b", "Chapitre Deux", "MARKER_EXCLUDED texte caché."),
        ],
        summarizable=[True, False],
    )
    plan = _plan(
        [_unit("u01", ["a"], tokens=a.tokens_own, title="Chapitre Un")],
        levels=[SummaryLevel.UNIT, SummaryLevel.BOOK],
    )
    ctx, _ports, strong = _setup([a, b], pages, plan=plan, concurrency=1)
    strong.script([SummaryText(summary="RESUME_A"), SummaryText(summary="RESUME_BOOK")])

    SummarizeStep().run(ctx)

    for call in strong.calls:
        assert "MARKER_EXCLUDED" not in _system(call)
        assert "MARKER_EXCLUDED" not in _user(call)


# --- P9-08 : document article --------------------------------------------------------------------


def test_article_produces_a_single_book_summary_without_plan_or_tree() -> None:
    """Vérifie P9-08 : pour un document `article`, l'étape produit un seul résumé, de
    niveau `book`, à partir d'un seul appel sur le texte complet, sans nécessiter
    `tree.json` (P7) ni `plan.json` (P8)."""
    text = "Texte de l'article complet. Deuxième phrase du même article."
    pages = [_page(1, text)]
    ctx, ports, strong = _setup(None, pages, kind=DocumentKind.ARTICLE, plan=None, concurrency=1)
    strong.script([SummaryText(summary="RESUME_ARTICLE")])

    result = SummarizeStep().run(ctx)

    assert result.status is StepStatus.DONE
    assert len(strong.calls) == 1
    [call] = strong.calls
    assert call.prompt_name == "p9_summarize_single"
    assert text in _user(call)
    summaries = _result(ports).summaries
    assert len(summaries) == 1
    assert summaries[0].level is SummaryLevel.BOOK
    assert summaries[0].target_id == "book"
    assert summaries[0].text == "RESUME_ARTICLE"


# --- P9-09 : plafond à max_summary_ratio du texte résumé ------------------------------------------


def test_missing_main_language_raises_undetermined_language_error() -> None:
    """Vérifie P9-03 : sans langue principale connue (`None` ou `und`, P0-05), l'étape
    refuse d'écrire un résumé plutôt que d'injecter une langue absurde dans le prompt."""
    (a,), pages = _chain([("a", "Chapitre Un", "Chapitre Un contenu.")])
    plan = _plan(
        [_unit("u01", ["a"], tokens=a.tokens_own, title="Chapitre Un")],
        levels=[SummaryLevel.UNIT, SummaryLevel.BOOK],
    )
    ctx, _ports, _strong = _setup([a], pages, plan=plan, main_language="und")

    with pytest.raises(UndeterminedLanguageError):
        SummarizeStep().run(ctx)


def test_concurrency_is_bounded_by_configured_max_workers() -> None:
    """Vérifie P9-02 : le nombre d'appels map exécutés simultanément ne dépasse jamais
    `concurrency` (ici 2), même avec davantage d'unités à résumer en parallèle."""
    specs = [(f"u{i}", f"Chapitre {i}", f"Chapitre {i} contenu.") for i in range(6)]
    nodes, pages = _chain(specs)
    plan = _plan(
        [
            _unit(f"unit{i:02d}", [f"u{i}"], tokens=nodes[i].tokens_own, title=f"Chapitre {i}")
            for i in range(6)
        ],
        levels=[SummaryLevel.UNIT, SummaryLevel.BOOK],
    )
    ctx, _ports, strong = _setup(nodes, pages, plan=plan, concurrency=2)
    strong.script([SummaryText(summary="x") for _ in range(7)])

    lock = threading.Lock()
    state = {"current": 0, "max_seen": 0}
    original_complete = strong.complete

    def _tracking_complete(request: object) -> object:
        with lock:
            state["current"] += 1
            state["max_seen"] = max(state["max_seen"], state["current"])
        try:
            time.sleep(0.02)
            return original_complete(request)  # type: ignore[arg-type]
        finally:
            with lock:
                state["current"] -= 1

    strong.complete = _tracking_complete  # type: ignore[method-assign]

    SummarizeStep().run(ctx)

    assert state["max_seen"] <= 2
    assert state["max_seen"] >= 2


def test_short_text_target_is_capped_by_max_summary_ratio() -> None:
    """Vérifie P9-09 : pour un texte court, la cible de longueur ne dépasse pas
    `max_summary_ratio` (30 % par défaut) du nombre de tokens du texte résumé, même si
    la cible par défaut du niveau (ici 1500 tokens) est plus grande."""
    short_text = "Petit texte très court."
    (a,), pages = _chain([("a", "Chapitre Un", short_text)])
    source_tokens = count_tokens(short_text)
    plan = _plan(
        [_unit("u01", ["a"], tokens=a.tokens_own, title="Chapitre Un")],
        levels=[SummaryLevel.UNIT, SummaryLevel.BOOK],
    )
    ctx, _ports, strong = _setup([a], pages, plan=plan, concurrency=1, ratio=0.3)
    strong.script([SummaryText(summary="x"), SummaryText(summary="y")])

    SummarizeStep().run(ctx)

    map_call = strong.calls[0]
    target = _target_tokens(map_call)
    assert target < ctx.config.steps.summarize.lengths_tokens.unit
    assert target <= source_tokens * 0.3 + 1
    assert target >= 1
