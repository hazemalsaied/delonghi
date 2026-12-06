"""Markdown report for the summary-evaluation benchmark (QA-09): per-case fidelity
and coverage scores, their mean, and a deterministic random sample for a human to
spot-check alongside the judge (QA-09's human-sampling requirement)."""

from __future__ import annotations

import random
from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class CaseResult:
    case: str
    fidelity: float
    coverage: float
    summary: str
    extractive_baseline: str
    rationale: str


def sample_for_human_review(
    results: Sequence[CaseResult], *, n: int, seed: int = 0
) -> list[CaseResult]:
    """QA-09's human sampling: `n` cases chosen deterministically (seeded), so a human
    reviewer can spot-check the judge's own scores on the same cases every run."""
    if n >= len(results):
        return list(results)
    rng = random.Random(seed)
    return sorted(rng.sample(list(results), n), key=lambda r: r.case)


def render_report(results: Sequence[CaseResult], *, human_sample: Sequence[CaseResult] = ()) -> str:
    if not results:
        return "# Évaluation des résumés\n\nAucun cas dans `benchmarks/summaries/cases/`.\n"

    lines = ["# Évaluation des résumés", "", "| Cas | Fidélité | Couverture |", "|---|---|---|"]
    for result in results:
        lines.append(f"| {result.case} | {result.fidelity:.2f} | {result.coverage:.2f} |")

    mean_fidelity = sum(r.fidelity for r in results) / len(results)
    mean_coverage = sum(r.coverage for r in results) / len(results)
    lines += ["", f"Moyenne : fidélité {mean_fidelity:.2f}, couverture {mean_coverage:.2f}.", ""]

    if human_sample:
        lines += ["## Échantillon pour relecture humaine", ""]
        for result in human_sample:
            lines += [
                f"### {result.case}",
                "",
                f"- Score du juge : fidélité {result.fidelity:.2f}, couverture {result.coverage:.2f}",
                f"- Justification du juge : {result.rationale}",
                "",
                "Résumé jugé :",
                f"> {result.summary}",
                "",
                "Base extractive (pour comparaison) :",
                f"> {result.extractive_baseline}",
                "",
            ]
    return "\n".join(lines)
