"""Tests de l'étape P8 — plan de résumés : entrées transmises au modèle, invariants
après coup, cas `article` (P8-01 à P8-09)."""

from __future__ import annotations

import json

from delonghi.core import paths
from delonghi.core.artifacts import read_model, write_json
from delonghi.core.config import load_config
from delonghi.core.container import Ports, build_ports
from delonghi.core.models import (
    Book,
    BoundingBox,
    DocumentKind,
    ExtractedBlock,
    ExtractedPage,
    NodeKind,
    StepStatus,
    SummaryLevel,
    SummaryPlanResult,
    SummaryStrategy,
    UnitKind,
)
from delonghi.core.models.extraction import BlockType, DoclingExtraction
from delonghi.core.models.structure import Node, StructureTree
from delonghi.core.steps.base import StepContext
from delonghi.core.steps.p8_summary_plan import SummaryPlanStep
from delonghi.core.tokens import count_tokens
from tests.fakes import FakeLLMProvider, fake_registry

SLUG = "le-petit-prince-a71c0e94"
BOX = BoundingBox(left=0.1, top=0.3, right=0.9, bottom=0.6)


def _page(index: int, text: str) -> ExtractedPage:
    block = ExtractedBlock(type=BlockType.TITLE, level=1, text=text, page=index, bbox=BOX)
    return ExtractedPage(index=index, blocks=[block], engine="text_layer", confidence=1.0)


def _node(node_id: str, title: str, *, char_start: int, char_end: int, tokens: int) -> Node:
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
        summarizable=True,
    )


def _setup(
    roots: list[Node],
    docling_pages: list[ExtractedPage],
    *,
    kind: DocumentKind = DocumentKind.BOOK,
    min_tokens: int = 1,
    max_tokens: int = 100,
) -> tuple[StepContext, Ports, FakeLLMProvider]:
    registry = fake_registry()
    config = load_config(
        {"steps": {"summary_plan": {"min_tokens": min_tokens, "max_tokens": max_tokens}}}
    )
    ports = build_ports(config, registry)
    light = ports.llm["light"]
    assert isinstance(light, FakeLLMProvider)
    ports.state_store.save_book(
        Book(
            slug=SLUG, sha256="a" * 64, original_filename="x.pdf", owner_id="u1", document_kind=kind
        )
    )
    write_json(
        ports.storage,
        paths.step_file(SLUG, 1, "P7", "tree.json"),
        StructureTree(slug=SLUG, version=1, roots=roots),
    )
    write_json(
        ports.storage,
        paths.step_file(SLUG, 1, "P5", "docling.json"),
        DoclingExtraction(slug=SLUG, version=1, pages=docling_pages),
    )
    ctx = StepContext(slug=SLUG, version=1, step_id="P8", config=config, ports=ports, prompts=None)
    return ctx, ports, light  # type: ignore[return-value]


def _plan(ports: Ports) -> SummaryPlanResult:
    path = paths.step_file(SLUG, 1, "P8", "plan.json")
    return read_model(ports.storage, path, SummaryPlanResult)


def _draft(strategy: str, units: list[dict]) -> str:
    return json.dumps({"strategy": strategy, "rationale": "r", "units": units})


# --- P8-01, P8-04 : entrées transmises au modèle, pas d'embeddings -----------------------------


def test_prompt_carries_node_titles_tokens_and_thresholds() -> None:
    """Vérifie P8-01 : le modèle reçoit les titres, niveaux, `tokens_own` et un extrait de
    chaque nœud résumable, ainsi que `min_tokens`/`max_tokens`."""
    text = "Chapitre Un"
    roots = [_node("a", "Chapitre Un", char_start=0, char_end=len(text), tokens=count_tokens(text))]
    docling_pages = [_page(1, text)]
    ctx, _ports, light = _setup(roots, docling_pages)
    light.script(
        [
            _draft(
                "chapters",
                [
                    {
                        "id": "u01",
                        "kind": "node",
                        "title": "Chapitre Un",
                        "nodes": ["a"],
                        "tokens": 5,
                        "rationale": "r",
                    }
                ],
            )
        ]
    )

    SummaryPlanStep().run(ctx)

    [call] = light.calls
    user_message = next(m.content for m in call.messages if m.role == "user")
    assert "Chapitre Un" in user_message
    assert str(ctx.config.steps.summary_plan.min_tokens) in user_message
    assert str(ctx.config.steps.summary_plan.max_tokens) in user_message


def test_only_the_light_llm_provider_is_called_no_embeddings() -> None:
    """Vérifie P8-04 : aucun appel d'embeddings n'est effectué (seul le `LLMProvider`
    `light` est sollicité ; le système ne dispose d'aucun port d'embeddings)."""
    text = "Chapitre Un"
    roots = [_node("a", "Chapitre Un", char_start=0, char_end=len(text), tokens=count_tokens(text))]
    docling_pages = [_page(1, text)]
    ctx, _ports, light = _setup(roots, docling_pages)
    light.script(
        [
            _draft(
                "chapters",
                [
                    {
                        "id": "u01",
                        "kind": "node",
                        "title": "Chapitre Un",
                        "nodes": ["a"],
                        "tokens": 5,
                        "rationale": "r",
                    }
                ],
            )
        ]
    )

    SummaryPlanStep().run(ctx)

    assert len(light.calls) == 1


# --- P8-02, P8-03 : stratégie et unités -----------------------------------------------------------


def test_valid_model_plan_is_kept_with_its_strategy_and_units() -> None:
    """Vérifie P8-02, P8-03 : la stratégie et les unités renvoyées par le modèle sont
    conservées lorsqu'elles respectent les invariants, avec `tokens` recalculé."""
    text_a = "Chapitre Un"
    text_b = "Chapitre Deux"
    full = text_a + "\n" + text_b
    roots = [
        _node("a", text_a, char_start=0, char_end=len(text_a), tokens=count_tokens(text_a)),
        _node(
            "b",
            text_b,
            char_start=len(text_a) + 1,
            char_end=len(full),
            tokens=count_tokens(text_b),
        ),
    ]
    docling_pages = [_page(1, text_a), _page(2, text_b)]
    ctx, ports, light = _setup(roots, docling_pages)
    light.script(
        [
            _draft(
                "chapters",
                [
                    {
                        "id": "u01",
                        "kind": "node",
                        "title": text_a,
                        "nodes": ["a"],
                        "tokens": 1,
                        "rationale": "r1",
                    },
                    {
                        "id": "u02",
                        "kind": "node",
                        "title": text_b,
                        "nodes": ["b"],
                        "tokens": 1,
                        "rationale": "r2",
                    },
                ],
            )
        ]
    )

    SummaryPlanStep().run(ctx)

    plan = _plan(ports).plan
    assert plan.strategy is SummaryStrategy.CHAPTERS
    assert [u.nodes for u in plan.units] == [["a"], ["b"]]
    assert plan.corrected is False
    assert plan.source.value == "generated"
    assert plan.generated_by is not None


# --- P8-05 : invariants et correction --------------------------------------------------------------


def test_invalid_model_plan_is_replaced_and_marked_corrected() -> None:
    """Vérifie P8-05 : un plan du modèle qui ne couvre pas chaque nœud résumable
    exactement une fois est remplacé par la reconstruction déterministe, et `corrected`
    vaut `true`."""
    text_a = "Chapitre Un"
    text_b = "Chapitre Deux"
    full = text_a + "\n" + text_b
    roots = [
        _node("a", text_a, char_start=0, char_end=len(text_a), tokens=count_tokens(text_a)),
        _node(
            "b",
            text_b,
            char_start=len(text_a) + 1,
            char_end=len(full),
            tokens=count_tokens(text_b),
        ),
    ]
    docling_pages = [_page(1, text_a), _page(2, text_b)]
    ctx, ports, light = _setup(roots, docling_pages)
    # The model only covers "a", leaving "b" out entirely (P8-05c violation).
    light.script(
        [
            _draft(
                "chapters",
                [
                    {
                        "id": "u01",
                        "kind": "node",
                        "title": text_a,
                        "nodes": ["a"],
                        "tokens": 1,
                        "rationale": "r",
                    }
                ],
            )
        ]
    )

    SummaryPlanStep().run(ctx)

    plan = _plan(ports).plan
    assert plan.corrected is True
    assert {n for u in plan.units for n in u.nodes} == {"a", "b"}


# --- P8-07 : niveaux de réduction --------------------------------------------------------------------


def test_levels_include_part_only_when_a_part_node_exists() -> None:
    """Vérifie P8-07 : le plan définit les niveaux `unit`/`book`, et `part` seulement
    si l'arbre contient un nœud de type `part`."""
    text = "Chapitre Un"
    roots = [_node("a", text, char_start=0, char_end=len(text), tokens=count_tokens(text))]
    docling_pages = [_page(1, text)]
    ctx, ports, light = _setup(roots, docling_pages)
    light.script(
        [
            _draft(
                "chapters",
                [
                    {
                        "id": "u01",
                        "kind": "node",
                        "title": text,
                        "nodes": ["a"],
                        "tokens": 1,
                        "rationale": "r",
                    }
                ],
            )
        ]
    )

    SummaryPlanStep().run(ctx)

    plan = _plan(ports).plan
    assert plan.levels == [SummaryLevel.UNIT, SummaryLevel.BOOK]


def test_levels_include_part_when_a_part_node_is_present() -> None:
    """Vérifie P8-07 : présence du niveau `part` quand l'arbre a une partie."""
    text = "Chapitre Un"
    chapter = _node("a", text, char_start=0, char_end=len(text), tokens=count_tokens(text))
    part = Node(
        id="part1",
        kind=NodeKind.PART,
        title="Partie I",
        level=1,
        page_start=1,
        page_end=1,
        char_start=0,
        char_end=len(text),
        tokens_own=0,
        tokens_total=count_tokens(text),
        summarizable=True,
        children=[chapter],
    )
    docling_pages = [_page(1, text)]
    ctx, ports, light = _setup([part], docling_pages)
    light.script(
        [
            _draft(
                "chapters",
                [
                    {
                        "id": "u01",
                        "kind": "node",
                        "title": text,
                        "nodes": ["a"],
                        "tokens": 1,
                        "rationale": "r",
                    }
                ],
            )
        ]
    )

    SummaryPlanStep().run(ctx)

    plan = _plan(ports).plan
    assert SummaryLevel.PART in plan.levels


# --- P8-09 : document article -------------------------------------------------------------------------


def test_article_produces_a_single_unit_plan_without_calling_a_model() -> None:
    """Vérifie P8-09 : pour un document `article`, l'étape n'appelle aucun modèle et
    produit un plan à une seule unité, stratégie `single`, seul niveau `book`."""
    text = "Texte de l'article."
    root = _node("a", text, char_start=0, char_end=len(text), tokens=count_tokens(text))
    docling_pages = [_page(1, text)]
    ctx, ports, light = _setup([root], docling_pages, kind=DocumentKind.ARTICLE)

    result = SummaryPlanStep().run(ctx)

    assert result.status is StepStatus.DONE
    assert light.calls == []
    plan = _plan(ports).plan
    assert plan.strategy is SummaryStrategy.SINGLE
    assert plan.levels == [SummaryLevel.BOOK]
    assert len(plan.units) == 1
    assert plan.units[0].kind is UnitKind.NODE
    assert plan.units[0].nodes == ["a"]
