"""Run the summary-evaluation benchmark (QA-09) over `benchmarks/summaries/cases/`
and write `report.md`. Each case is a pair `caseNN_source.txt` + `caseNN_summary.txt`
(UTF-8) — see `README.md`.

Real LLM judge calls (QA-06, `@pytest.mark.live` only) are priced from
`config/pricing.yaml` (USE-02) through the same `local_registry`/`build_ports` as the
real pipeline (T-030), so usage lands in one `UsageLedger`. A dataset item and a
score per case are published to Langfuse (OBS-15, OBS-16) when
`LANGFUSE_PUBLIC_KEY`/`LANGFUSE_SECRET_KEY` are set; without them, the benchmark
still runs and simply skips that publishing step (logged once by
`delonghi.adapters.providers.langfuse_datasets`, never a hard failure).
"""

from __future__ import annotations

import logging
import tempfile
from pathlib import Path

from benchmarks.summaries.extractive import extractive_summary
from benchmarks.summaries.report import CaseResult, render_report, sample_for_human_review
from benchmarks.summaries.schemas import JudgeScore
from delonghi.adapters.local.state_store import SqliteStateStore
from delonghi.adapters.local.storage import LocalStorage
from delonghi.adapters.local.usage_ledger import SqliteUsageLedger
from delonghi.adapters.providers.langfuse_datasets import (
    add_dataset_item,
    ensure_dataset,
    exceeds_quota,
    langfuse_client_from_env,
    project_monthly_units,
    record_judge_scores,
)
from delonghi.adapters.registry import local_registry
from delonghi.core.config import load_config
from delonghi.core.container import Ports, build_ports
from delonghi.core.errors import InvalidModelOutputError
from delonghi.core.ports import CallContext, ChatMessage, LLMRequest
from delonghi.core.pricing import load_pricing
from delonghi.core.prompts import PromptRegistry

CASES_DIR = Path(__file__).parent / "cases"
REPORT_PATH = Path(__file__).parent / "report.md"
PRICING_PATH = Path(__file__).resolve().parents[2] / "config" / "pricing.yaml"
SLUG = "summary-eval-benchmark-00000000"
DATASET_NAME = "summary-eval"
JUDGE_PROMPT = ("eval_summary_judge", 1)

# OBS-18: a rough per-case Langfuse footprint — one real generation for the judge's
# own LLM call (when config.tracer == "langfuse", OBS-06/OBS-09), plus the dedicated
# evaluation generation and its two scores created by `record_judge_scores` — and a
# monthly volume of judged cases (not pipeline documents; distinct from OPEN-09's
# per-document estimate for the main pipeline).
OBSERVATIONS_PER_DOCUMENT = 4
CASES_PER_MONTH_ESTIMATE = 200
HUMAN_SAMPLE_SIZE = 3

_LOGGER = logging.getLogger(__name__)


def discover_cases(cases_dir: Path) -> list[tuple[str, str, str]]:
    """`(case_id, source_text, summary)`, sorted by case id."""
    cases: list[tuple[str, str, str]] = []
    for source_path in sorted(cases_dir.glob("*_source.txt")):
        case_id = source_path.stem.removesuffix("_source")
        summary_path = cases_dir / f"{case_id}_summary.txt"
        if summary_path.is_file():
            cases.append(
                (
                    case_id,
                    source_path.read_text(encoding="utf-8"),
                    summary_path.read_text(encoding="utf-8"),
                )
            )
    return cases


def _ports(run_dir: Path) -> Ports:
    config = load_config()
    storage = LocalStorage(run_dir)
    store = SqliteStateStore(run_dir / "state.db")
    ledger = SqliteUsageLedger(run_dir / "usage.db")
    registry = local_registry(storage, store, ledger)
    grid = load_pricing(PRICING_PATH)
    return build_ports(config, registry, pricing_grid=grid)


def judge_case(
    ports: Ports, prompts: PromptRegistry, source_text: str, summary: str
) -> tuple[JudgeScore, str]:
    """QA-09: fidelity/coverage from the LLM judge, against the extractive baseline."""
    baseline = extractive_summary(source_text)
    rendered = prompts.get(*JUDGE_PROMPT).render(
        source_text=source_text, extractive_baseline=baseline, summary=summary
    )
    response = ports.llm["strong"].complete(
        LLMRequest(
            context=CallContext(slug=SLUG, version=1, step="P9"),
            prompt_name=rendered.name,
            prompt_version=rendered.version,
            messages=[
                ChatMessage(role="system", content=rendered.system),
                ChatMessage(role="user", content=rendered.user),
            ],
            output_schema=JudgeScore,
        )
    )
    if not isinstance(response.parsed, JudgeScore):
        raise InvalidModelOutputError(f"{rendered.name}: no structured output")
    return response.parsed, baseline


def main() -> None:
    cases = discover_cases(CASES_DIR)
    if not cases:
        REPORT_PATH.write_text(render_report([]), encoding="utf-8")
        print(f"No case found in {CASES_DIR}; see README.md. Wrote an empty {REPORT_PATH}.")
        return

    client = langfuse_client_from_env()
    if client is not None:
        ensure_dataset(client, DATASET_NAME, description="Summary-evaluation benchmark (QA-09)")

    results: list[CaseResult] = []
    with tempfile.TemporaryDirectory() as tmp:
        ports = _ports(Path(tmp))
        prompts = PromptRegistry.from_repository()
        for case_id, source_text, summary in cases:
            score, baseline = judge_case(ports, prompts, source_text, summary)
            results.append(
                CaseResult(
                    case=case_id,
                    fidelity=score.fidelity,
                    coverage=score.coverage,
                    summary=summary,
                    extractive_baseline=baseline,
                    rationale=score.rationale,
                )
            )
            if client is not None:
                add_dataset_item(
                    client,
                    DATASET_NAME,
                    input={"source_text": source_text},
                    expected_output={"summary": summary},
                    metadata={"case": case_id},
                )
                record_judge_scores(
                    client,
                    name=case_id,
                    source_text=source_text,
                    summary=summary,
                    fidelity=score.fidelity,
                    coverage=score.coverage,
                    rationale=score.rationale,
                )

    projected = project_monthly_units(OBSERVATIONS_PER_DOCUMENT, CASES_PER_MONTH_ESTIMATE)
    if exceeds_quota(projected):
        _LOGGER.warning(
            "Projected Langfuse usage (%d units/month) exceeds the free quota; "
            "consider lowering sample_rate for P11 and P5's vision fallback first (OBS-18).",
            projected,
        )

    human_sample = sample_for_human_review(results, n=HUMAN_SAMPLE_SIZE)
    REPORT_PATH.write_text(render_report(results, human_sample=human_sample), encoding="utf-8")
    print(f"Wrote {REPORT_PATH} ({len(cases)} cases).")


if __name__ == "__main__":
    main()
