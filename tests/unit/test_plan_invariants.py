"""Tests de `delonghi.core.plan.invariants` : invariants du plan de résumés (P8-05) et
scission d'un nœud feuille surdimensionné (P8-06)."""

from __future__ import annotations

import itertools

from delonghi.core.models.enums import NodeKind, UnitKind
from delonghi.core.models.structure import Node
from delonghi.core.models.summaries import SummaryUnit
from delonghi.core.plan.invariants import (
    check_and_correct,
    flatten_summarizable,
    part_of,
    split_leaf,
)


def _node(
    node_id: str,
    title: str,
    *,
    kind: NodeKind = NodeKind.CHAPTER,
    level: int = 1,
    char_start: int,
    char_end: int,
    tokens_own: int | None = None,
    summarizable: bool = True,
    children: list[Node] | None = None,
) -> Node:
    children = children or []
    tokens_total = tokens_own if tokens_own is not None else char_end - char_start
    if tokens_own is None:
        tokens_own = tokens_total - sum(c.tokens_total for c in children)
    else:
        tokens_total = tokens_own + sum(c.tokens_total for c in children)
    return Node(
        id=node_id,
        kind=kind,
        title=title,
        level=level,
        page_start=1,
        page_end=1,
        char_start=char_start,
        char_end=char_end,
        tokens_own=tokens_own,
        tokens_total=tokens_total,
        summarizable=summarizable,
        children=children,
    )


def _unit(
    unit_id: str, nodes: list[str], tokens: int, *, kind: UnitKind = UnitKind.NODE
) -> SummaryUnit:
    return SummaryUnit(
        id=unit_id, kind=kind, title=unit_id, nodes=nodes, tokens=tokens, rationale="r"
    )


# --- flatten_summarizable / part_of ------------------------------------------------------------


def test_flatten_summarizable_visits_every_depth_in_document_order() -> None:
    """Vérifie P8-05c : chaque nœud résumable, à toute profondeur, apparaît une fois,
    dans l'ordre du document (le parent avant ses enfants)."""
    child = _node("c1", "Section", char_start=10, char_end=20, level=2)
    parent = _node("p1", "Chapitre", char_start=0, char_end=20, children=[child])
    skipped = _node(
        "b1", "Biblio", char_start=20, char_end=30, kind=NodeKind.BIBLIOGRAPHY, summarizable=False
    )

    flat = flatten_summarizable([parent, skipped])

    assert [n.id for n in flat] == ["p1", "c1"]


def test_part_of_tracks_the_closest_part_ancestor() -> None:
    """Vérifie P8-05b : chaque nœud reçoit l'id de son ancêtre `part` le plus proche, ou
    `None` hors de toute partie."""
    chapter = _node("c1", "Chapitre", char_start=10, char_end=20)
    part = _node(
        "part1", "Partie I", kind=NodeKind.PART, char_start=0, char_end=20, children=[chapter]
    )
    outside = _node("o1", "Avant-propos", kind=NodeKind.PREFACE, char_start=20, char_end=30)

    parts = part_of([part, outside])

    assert parts == {"part1": None, "c1": "part1", "o1": None}


# --- check_and_correct : plan valide accepté tel quel -------------------------------------------


def test_a_valid_plan_is_accepted_with_tokens_recomputed() -> None:
    """Vérifie P8-05 : un plan dont les unités sont contiguës, ne traversent pas de
    partie, couvrent chaque nœud exactement une fois et respectent les bornes de
    tokens est accepté, avec `tokens` recalculé exactement (pas l'estimation du modèle)."""
    a = _node("a", "Chapitre un", char_start=0, char_end=2000, tokens_own=2000)
    b = _node("b", "Chapitre deux", char_start=2000, char_end=4000, tokens_own=2000)
    full_text = "x" * 4000
    units = [_unit("u01", ["a"], tokens=999999), _unit("u02", ["b"], tokens=1)]

    result, corrected = check_and_correct(
        units, [a, b], full_text, min_tokens=1500, max_tokens=12000
    )

    assert corrected is False
    assert [(u.id, u.tokens) for u in result] == [("u01", 2000), ("u02", 2000)]


# --- check_and_correct : P8-05(a) contiguïté -----------------------------------------------------


def test_non_consecutive_nodes_in_one_unit_trigger_a_rebuild() -> None:
    """Vérifie P8-05a : une unité qui regroupe des nœuds non consécutifs est rejetée et
    le plan est reconstruit déterministiquement."""
    a = _node("a", "Chapitre un", char_start=0, char_end=1600, tokens_own=1600)
    b = _node("b", "Chapitre deux", char_start=1600, char_end=3200, tokens_own=1600)
    c = _node("c", "Chapitre trois", char_start=3200, char_end=4800, tokens_own=1600)
    full_text = "x" * 4800
    # u01 groups a and c, skipping b entirely (non-consecutive and incomplete coverage).
    units = [_unit("u01", ["a", "c"], tokens=3200), _unit("u02", ["b"], tokens=1600)]

    result, corrected = check_and_correct(
        units, [a, b, c], full_text, min_tokens=1500, max_tokens=12000
    )

    assert corrected is True
    assert {n for u in result for n in u.nodes} == {"a", "b", "c"}


# --- check_and_correct : P8-05(b) frontière de partie --------------------------------------------


def test_a_unit_crossing_a_part_boundary_triggers_a_rebuild() -> None:
    """Vérifie P8-05b : une unité qui regroupe des nœuds de deux parties différentes est
    rejetée."""
    a = _node("a", "Chapitre 1.1", char_start=0, char_end=100, tokens_own=100)
    b = _node("b", "Chapitre 2.1", char_start=100, char_end=200, tokens_own=100)
    part1 = _node("part1", "Partie I", kind=NodeKind.PART, char_start=0, char_end=100, children=[a])
    part2 = _node(
        "part2", "Partie II", kind=NodeKind.PART, char_start=100, char_end=200, children=[b]
    )
    full_text = "x" * 200
    units = [_unit("u01", ["a", "b"], tokens=200)]

    result, corrected = check_and_correct(
        units, [part1, part2], full_text, min_tokens=50, max_tokens=12000
    )

    assert corrected is True
    assert {n for u in result for n in u.nodes} == {"a", "b"}
    assert all(len(u.nodes) == 1 for u in result)


# --- check_and_correct : P8-05(c) couverture exacte -----------------------------------------------


def test_a_node_missing_from_every_unit_triggers_a_rebuild() -> None:
    """Vérifie P8-05c : un nœud résumable absent de toute unité est une couverture
    incomplète, rejetée."""
    a = _node("a", "Chapitre un", char_start=0, char_end=1600, tokens_own=1600)
    b = _node("b", "Chapitre deux", char_start=1600, char_end=3200, tokens_own=1600)
    full_text = "x" * 3200
    units = [_unit("u01", ["a"], tokens=1600)]  # b is never covered

    result, corrected = check_and_correct(
        units, [a, b], full_text, min_tokens=1500, max_tokens=12000
    )

    assert corrected is True
    assert {n for u in result for n in u.nodes} == {"a", "b"}


def test_a_node_covered_twice_triggers_a_rebuild() -> None:
    """Vérifie P8-05c : un nœud couvert par deux unités différentes est rejeté."""
    a = _node("a", "Chapitre un", char_start=0, char_end=1600, tokens_own=1600)
    full_text = "x" * 1600
    units = [_unit("u01", ["a"], tokens=1600), _unit("u02", ["a"], tokens=1600)]

    result, corrected = check_and_correct(units, [a], full_text, min_tokens=1500, max_tokens=12000)

    assert corrected is True
    assert {n for u in result for n in u.nodes} == {"a"}


# --- check_and_correct : P8-05(d) bornes de tokens -------------------------------------------------


def test_a_unit_exceeding_max_tokens_triggers_a_rebuild() -> None:
    """Vérifie P8-05d : une unité dont les tokens dépassent `max_tokens` est rejetée."""
    a = _node("a", "Chapitre un", char_start=0, char_end=100, tokens_own=100)
    b = _node("b", "Chapitre deux", char_start=100, char_end=200, tokens_own=100)
    full_text = "x" * 200
    units = [_unit("u01", ["a", "b"], tokens=200)]  # 200 > max_tokens(150)

    result, corrected = check_and_correct(units, [a, b], full_text, min_tokens=50, max_tokens=150)

    assert corrected is True
    assert sum(u.tokens for u in result) <= 200


def test_two_adjacent_short_units_that_could_merge_trigger_a_rebuild() -> None:
    """Vérifie P8-05d : deux unités voisines, de même partie, chacune sous `min_tokens`,
    qui pourraient être fusionnées sans dépasser `max_tokens`, ne sont pas acceptées
    séparées : il n'y a alors pas de « voisin non regroupable » justifiant l'exception."""
    a = _node("a", "Chapitre un", char_start=0, char_end=100, tokens_own=100)
    b = _node("b", "Chapitre deux", char_start=100, char_end=200, tokens_own=100)
    full_text = "x" * 200
    units = [_unit("u01", ["a"], tokens=100), _unit("u02", ["b"], tokens=100)]

    result, corrected = check_and_correct(
        units, [a, b], full_text, min_tokens=150, max_tokens=12000
    )

    assert corrected is True
    assert len(result) == 1
    assert set(result[0].nodes) == {"a", "b"}


def test_an_isolated_short_node_with_no_groupable_neighbour_is_accepted() -> None:
    """Vérifie P8-05d : un nœud isolé plus court que `min_tokens`, sans voisin de même
    partie pour se regrouper, reste accepté seul."""
    a = _node("a", "Chapitre un", char_start=0, char_end=100, tokens_own=100)
    part1 = _node("part1", "Partie I", kind=NodeKind.PART, char_start=0, char_end=100, children=[a])
    b = _node("b", "Chapitre deux", char_start=100, char_end=200, tokens_own=100)
    part2 = _node(
        "part2", "Partie II", kind=NodeKind.PART, char_start=100, char_end=200, children=[b]
    )
    full_text = "x" * 200
    units = [_unit("u01", ["a"], tokens=100), _unit("u02", ["b"], tokens=100)]

    result, corrected = check_and_correct(
        units, [part1, part2], full_text, min_tokens=150, max_tokens=12000
    )

    assert corrected is False
    assert [u.nodes for u in result] == [["a"], ["b"]]


# --- split_leaf : P8-06 ----------------------------------------------------------------------------


def test_split_leaf_breaks_an_oversized_node_at_paragraph_boundaries() -> None:
    """Vérifie P8-06 : un nœud feuille surdimensionné est scindé aux frontières de
    paragraphes (les blocs joints par un saut de ligne), chaque morceau sous
    `max_tokens`, et la réunion des morceaux couvre exactement la plage du nœud."""
    paragraphs = ["mot " * 50, "texte " * 50, "fin " * 50]
    body = "\n".join(p.strip() for p in paragraphs)
    full_text = "Préambule.\n" + body
    node = _node("leaf", "Chapitre long", char_start=11, char_end=len(full_text), tokens_own=9999)

    pieces = split_leaf(node, full_text, max_tokens=60, start_index=1)

    assert len(pieces) >= 2
    assert all(p.kind.value == "split" for p in pieces)
    assert all(p.parent_unit == "leaf" for p in pieces)
    assert pieces[0].char_start == node.char_start
    assert pieces[-1].char_end == node.char_end
    for first, second in itertools.pairwise(pieces):
        assert first.char_end == second.char_start
    assert all(p.tokens <= 60 or len(p.nodes) == 1 for p in pieces)


def test_a_hand_edited_split_with_a_gap_is_rejected_and_rebuilt() -> None:
    """Vérifie P8-06, P8-08 : un plan modifié à la main dont les morceaux d'une scission
    laissent un trou (ou un recouvrement) dans la plage du nœud scindé est rejeté — pas
    accepté tel quel juste parce que chaque morceau, pris isolément, semble valide — et
    le plan est reconstruit."""
    node = _node("leaf", "Chapitre long", char_start=0, char_end=100, tokens_own=100)
    full_text = "x" * 100
    # Gap between the two pieces: [0, 40) and [50, 100), missing [40, 50).
    units = [
        _unit("u01", ["leaf"], tokens=40),
        _unit("u02", ["leaf"], tokens=50),
    ]
    units[0] = units[0].model_copy(
        update={"kind": UnitKind.SPLIT, "parent_unit": "leaf", "char_start": 0, "char_end": 40}
    )
    units[1] = units[1].model_copy(
        update={"kind": UnitKind.SPLIT, "parent_unit": "leaf", "char_start": 50, "char_end": 100}
    )

    result, corrected = check_and_correct(units, [node], full_text, min_tokens=10, max_tokens=1000)

    assert corrected is True
    assert {n for u in result for n in u.nodes} == {"leaf"}


def test_a_node_covered_by_both_a_plain_unit_and_a_split_group_is_rejected() -> None:
    """Vérifie P8-05c : un nœud couvert à la fois par une unité `node` classique et par
    un groupe de scission portant sur ce même nœud est une double couverture, rejetée
    même si le groupe de scission lui-même recouvre exactement la plage du nœud."""
    node = _node("leaf", "Chapitre long", char_start=0, char_end=100, tokens_own=100)
    full_text = "x" * 100
    units = [
        _unit("u01", ["leaf"], tokens=100),
        _unit("u02", ["leaf"], tokens=50).model_copy(
            update={"kind": UnitKind.SPLIT, "parent_unit": "leaf", "char_start": 0, "char_end": 50}
        ),
        _unit("u03", ["leaf"], tokens=50).model_copy(
            update={
                "kind": UnitKind.SPLIT,
                "parent_unit": "leaf",
                "char_start": 50,
                "char_end": 100,
            }
        ),
    ]

    result, corrected = check_and_correct(units, [node], full_text, min_tokens=10, max_tokens=1000)

    assert corrected is True
    assert {n for u in result for n in u.nodes} == {"leaf"}
    # Whatever the rebuild produces, "leaf" must be covered exactly once, not three times.
    assert sum(u.nodes.count("leaf") for u in result) == 1


def test_a_lone_oversized_node_from_the_model_is_split_without_being_a_correction() -> None:
    """Vérifie P8-05, P8-06 : un nœud isolé qui dépasse `max_tokens` à lui seul, proposé
    par le modèle comme une simple unité `node` (il n'a vu qu'un extrait, pas de quoi
    placer une coupure), est scindé mécaniquement — ce n'est pas une violation de (d),
    donc `corrected` reste `false`."""
    paragraphs = ["mot " * 50 for _ in range(6)]
    body = "\n".join(p.strip() for p in paragraphs)
    node = _node("leaf", "Chapitre long", char_start=0, char_end=len(body), tokens_own=9999)
    units = [_unit("u01", ["leaf"], tokens=9999999)]

    result, corrected = check_and_correct(units, [node], body, min_tokens=10, max_tokens=60)

    assert corrected is False
    assert len(result) >= 2
    assert all(u.kind.value == "split" for u in result)
    assert all(u.tokens <= 60 for u in result)


def test_rebuild_still_splits_a_lone_oversized_leaf_when_other_invariants_fail() -> None:
    """Vérifie P8-05, P8-06 : quand le plan doit de toute façon être reconstruit (ici,
    couverture incomplète), la reconstruction scinde elle aussi un nœud isolé qui
    dépasse `max_tokens` à lui seul."""
    paragraphs = ["mot " * 50 for _ in range(6)]
    body = "\n".join(p.strip() for p in paragraphs)
    leaf = _node("leaf", "Chapitre long", char_start=0, char_end=len(body), tokens_own=9999)
    other = _node(
        "other", "Autre chapitre", char_start=len(body) + 1, char_end=len(body) + 20, tokens_own=19
    )
    full_text = body + "\n" + "x" * 19
    units = [_unit("u01", ["leaf"], tokens=9999999)]  # "other" is never covered

    result, corrected = check_and_correct(
        units, [leaf, other], full_text, min_tokens=10, max_tokens=60
    )

    assert corrected is True
    assert {n for u in result for n in u.nodes} == {"leaf", "other"}
    assert all(u.tokens <= 60 for u in result if u.nodes == ["leaf"])
