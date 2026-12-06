"""Tests de `benchmarks.summaries.report` : échantillonnage humain déterministe et
rendu du rapport Markdown (QA-09)."""

from __future__ import annotations

from benchmarks.summaries.report import CaseResult, render_report, sample_for_human_review


def _result(case: str, fidelity: float = 0.8, coverage: float = 0.7) -> CaseResult:
    return CaseResult(
        case=case,
        fidelity=fidelity,
        coverage=coverage,
        summary=f"résumé de {case}",
        extractive_baseline=f"base de {case}",
        rationale=f"justification de {case}",
    )


def test_sample_for_human_review_returns_everything_when_n_is_at_least_total() -> None:
    """Vérifie QA-09 : si `n` est supérieur ou égal au nombre de cas, l'échantillon
    humain renvoie tous les résultats (copie) — borne haute de l'échantillonnage."""
    results = [_result("a"), _result("b"), _result("c")]

    sample = sample_for_human_review(results, n=3, seed=0)

    assert len(sample) == 3
    assert {r.case for r in sample} == {"a", "b", "c"}

    sample_more = sample_for_human_review(results, n=10, seed=0)
    assert len(sample_more) == 3


def test_sample_for_human_review_returns_exactly_n_items_when_fewer_than_total() -> None:
    """Vérifie QA-09 : avec `n` strictement inférieur au nombre de cas, l'échantillon
    contient exactement `n` résultats."""
    results = [_result(f"case-{i}") for i in range(10)]

    sample = sample_for_human_review(results, n=3, seed=0)

    assert len(sample) == 3
    assert len({r.case for r in sample}) == 3


def test_sample_for_human_review_is_deterministic_for_a_given_seed() -> None:
    """Vérifie QA-09 : le tirage est déterministe — le même `seed` sur le même jeu de
    résultats produit toujours le même échantillon, condition nécessaire à la
    reproductibilité des revues humaines."""
    results = [_result(f"case-{i}") for i in range(20)]

    first = sample_for_human_review(results, n=5, seed=42)
    second = sample_for_human_review(results, n=5, seed=42)

    assert [r.case for r in first] == [r.case for r in second]


def test_sample_for_human_review_result_is_sorted_by_case() -> None:
    """Vérifie QA-09 : l'échantillon renvoyé est trié par identifiant de cas, pour un
    rapport stable et lisible, indépendamment de l'ordre de tirage."""
    results = [_result(f"case-{i}") for i in range(20)]

    sample = sample_for_human_review(results, n=5, seed=7)

    assert [r.case for r in sample] == sorted(r.case for r in sample)


def test_sample_for_human_review_different_seeds_can_differ() -> None:
    """Vérifie QA-09 : des graines différentes peuvent produire des échantillons
    différents (le tirage n'est pas figé indépendamment de `seed`)."""
    results = [_result(f"case-{i}") for i in range(30)]

    samples = {
        tuple(r.case for r in sample_for_human_review(results, n=5, seed=s)) for s in range(10)
    }

    assert len(samples) > 1


def test_render_report_on_empty_results_mentions_no_case_found_without_error() -> None:
    """Vérifie QA-09 : sans aucun résultat, le rapport est un texte Markdown qui
    mentionne explicitement l'absence de cas, sans lever d'erreur."""
    report = render_report([])

    assert isinstance(report, str)
    assert "no case" in report.lower() or "aucun cas" in report.lower()


def test_render_report_lists_every_case_with_rounded_scores() -> None:
    """Vérifie QA-09 : le rapport contient un tableau avec une ligne par cas, les
    scores de fidélité et de couverture arrondis à deux décimales."""
    results = [_result("alpha", fidelity=0.666, coverage=0.333)]

    report = render_report(results)

    assert "alpha" in report
    assert "0.67" in report
    assert "0.33" in report


def test_render_report_shows_average_fidelity_and_coverage_over_all_results() -> None:
    """Vérifie QA-09 : le rapport affiche la moyenne de fidélité et de couverture sur
    l'ensemble des résultats, pas seulement sur l'échantillon humain."""
    results = [
        _result("a", fidelity=1.0, coverage=0.0),
        _result("b", fidelity=0.0, coverage=1.0),
    ]
    sample = [results[0]]

    report = render_report(results, human_sample=sample)

    # Moyenne de fidélité = 0.5, moyenne de couverture = 0.5, sur les deux cas, pas
    # seulement sur l'unique cas de l'échantillon humain.
    assert "0.50" in report


def test_render_report_without_human_sample_has_no_human_review_section() -> None:
    """Vérifie QA-09 : sans échantillon humain, aucune section de revue humaine
    n'apparaît dans le rapport (absence de justification, de résumé jugé ou de base
    extractive hors tableau)."""
    results = [_result("alpha")]

    report = render_report(results, human_sample=())

    assert "justification de alpha" not in report
    assert "résumé de alpha" not in report
    assert "base de alpha" not in report


def test_render_report_with_human_sample_lists_rationale_summary_and_baseline() -> None:
    """Vérifie QA-09 : avec un échantillon humain non vide, une section supplémentaire
    liste chaque cas de l'échantillon avec son score, sa justification, le résumé
    jugé et la base extractive."""
    results = [_result("alpha", fidelity=0.9, coverage=0.8), _result("beta")]
    sample = [results[0]]

    report = render_report(results, human_sample=sample)

    assert "alpha" in report
    assert "justification de alpha" in report
    assert "résumé de alpha" in report
    assert "base de alpha" in report
    # Le cas "beta" n'est pas dans l'échantillon humain : pas de justification pour lui.
    assert "justification de beta" not in report
