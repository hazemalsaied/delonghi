"""Tests de `delonghi.core.toc.offsets` : résolution des segments de décalage (P6-04)."""

from __future__ import annotations

from delonghi.core.models.enums import NumberingSystem
from delonghi.core.toc.offsets import OffsetPoint, build_segments, resolve_offsets


def _points(*offsets_and_pages: tuple[int, int]) -> list[OffsetPoint]:
    return [
        OffsetPoint(declared_value=value, pdf_page=value + offset)
        for value, offset in offsets_and_pages
    ]


def test_persistent_change_over_two_entries_starts_a_new_segment() -> None:
    """Vérifie P6-04 : un changement de décalage soutenu sur au moins deux entrées
    consécutives est une rupture de segment, reflétée dans le décalage résolu."""
    points = _points((10, 2), (20, 2), (30, 5), (40, 5))

    assert resolve_offsets(points) == [2, 2, 5, 5]


def test_isolated_single_point_deviation_is_smoothed_to_the_surrounding_segment() -> None:
    """Vérifie P6-04 : un écart isolé, encadré des deux côtés par le même décalage, n'est
    pas une rupture : il est résolu au décalage du segment environnant, pas à sa propre
    valeur mesurée."""
    points = _points((10, 2), (20, 2), (30, 13), (40, 2), (50, 2))

    assert resolve_offsets(points) == [2, 2, 2, 2, 2]


def test_a_deviation_at_the_very_start_has_nothing_to_be_surrounded_by() -> None:
    """Vérifie P6-04 : un écart d'une seule entrée en tête de séquence n'a pas de segment
    précédent pour le « encadrer » : il reste sa propre valeur, non lissé."""
    points = _points((10, 7), (20, 2), (30, 2), (40, 2))

    assert resolve_offsets(points) == [7, 2, 2, 2]


def test_a_deviation_at_the_very_end_has_nothing_to_be_surrounded_by() -> None:
    """Vérifie P6-04 : de même en fin de séquence."""
    points = _points((10, 2), (20, 2), (30, 2), (40, 9))

    assert resolve_offsets(points) == [2, 2, 2, 9]


def test_build_segments_merges_the_smoothed_isolated_deviation_into_one_segment() -> None:
    """Vérifie P6-04, P6-07 : `build_segments` produit un unique `OffsetSegment` couvrant
    un écart isolé lissé, pas un segment séparé pour lui."""
    points = _points((10, 2), (20, 2), (30, 13), (40, 2), (50, 2))

    segments = build_segments(points, NumberingSystem.ARABIC)

    assert len(segments) == 1
    assert (segments[0].from_pdf_page, segments[0].to_pdf_page, segments[0].offset) == (12, 52, 2)


def test_build_segments_splits_on_a_genuine_persistent_change() -> None:
    """Vérifie P6-04 : `build_segments` produit un segment par changement de décalage
    soutenu sur au moins deux entrées."""
    points = _points((10, 2), (20, 2), (30, 5), (40, 5))

    segments = build_segments(points, NumberingSystem.ARABIC)

    assert [(s.from_pdf_page, s.to_pdf_page, s.offset) for s in segments] == [
        (12, 22, 2),
        (35, 45, 5),
    ]
