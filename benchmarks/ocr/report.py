"""Markdown report for the OCR benchmark (QA-08): CER, WER, time and cost per page
and per engine, aggregated into per-engine averages."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class PageResult:
    """One engine's result on one benchmark page."""

    page: str
    engine: str
    cer: float
    wer: float
    duration_s: float
    cost_usd: float


@dataclass(frozen=True)
class EngineSummary:
    engine: str
    pages: int
    mean_cer: float
    mean_wer: float
    mean_duration_s: float
    total_cost_usd: float


def summarize(results: Sequence[PageResult]) -> list[EngineSummary]:
    """One `EngineSummary` per engine, in first-seen order."""
    engines: list[str] = []
    by_engine: dict[str, list[PageResult]] = {}
    for result in results:
        by_engine.setdefault(result.engine, []).append(result)
        if result.engine not in engines:
            engines.append(result.engine)
    summaries = []
    for engine in engines:
        rows = by_engine[engine]
        n = len(rows)
        summaries.append(
            EngineSummary(
                engine=engine,
                pages=n,
                mean_cer=sum(r.cer for r in rows) / n,
                mean_wer=sum(r.wer for r in rows) / n,
                mean_duration_s=sum(r.duration_s for r in rows) / n,
                total_cost_usd=sum(r.cost_usd for r in rows),
            )
        )
    return summaries


def render_report(results: Sequence[PageResult]) -> str:
    """The full Markdown report: a per-engine summary table, then the per-page detail."""
    lines = ["# OCR benchmark (QA-08)", ""]
    summaries = summarize(results)
    if not summaries:
        lines.append("No page in the benchmark corpus yet (`benchmarks/ocr/pages/`).")
        return "\n".join(lines) + "\n"

    lines += [
        "## Summary",
        "",
        "| Engine | Pages | Mean CER | Mean WER | Mean time (s) | Total cost (USD) |",
        "|---|---|---|---|---|---|",
    ]
    for s in summaries:
        lines.append(
            f"| {s.engine} | {s.pages} | {s.mean_cer:.3f} | {s.mean_wer:.3f} | "
            f"{s.mean_duration_s:.2f} | {s.total_cost_usd:.4f} |"
        )

    lines += [
        "",
        "## Detail",
        "",
        "| Page | Engine | CER | WER | Time (s) | Cost (USD) |",
        "|---|---|---|---|---|---|",
    ]
    for r in results:
        lines.append(
            f"| {r.page} | {r.engine} | {r.cer:.3f} | {r.wer:.3f} | {r.duration_s:.2f} | {r.cost_usd:.4f} |"
        )
    return "\n".join(lines) + "\n"
