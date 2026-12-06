"""Langfuse datasets and scores for the summary-evaluation benchmark (QA-09, OBS-15,
OBS-16, OBS-18) — side benchmark tooling used only by `benchmarks/summaries/run.py`,
not the main pipeline's `Tracer` port (ADR-017): that port's hierarchy is scoped to
generations/spans opened during a pipeline run, and a persisted `Summary` keeps no
historical Langfuse id (USE-01/DATA-11 do not cover it) for this offline, after-the-
fact evaluation to reattach a score to. Each judged case therefore gets its own
explicit generation, created here, which IS "the generation concerned" (OBS-15) for
that evaluation.

A Langfuse failure never fails the benchmark (the same principle as the `Tracer`
port's OBS-13): every call here is guarded and logs a `warning` on error.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Callable, Mapping
from typing import Any

logger = logging.getLogger(__name__)

LANGFUSE_FREE_QUOTA_UNITS_PER_MONTH = 50_000
"""ADR-017's Hobby plan quota (OBS-18)."""


def langfuse_client_from_env(
    env: Mapping[str, str] | None = None, *, client_factory: Callable[..., Any] | None = None
) -> Any | None:
    """A real Langfuse client from `LANGFUSE_PUBLIC_KEY`/`LANGFUSE_SECRET_KEY` (CFG-06:
    secrets only from the environment), or `None` without both keys — the benchmark
    then simply skips Langfuse publishing."""
    variables = os.environ if env is None else env
    public_key = variables.get("LANGFUSE_PUBLIC_KEY")
    secret_key = variables.get("LANGFUSE_SECRET_KEY")
    if not public_key or not secret_key:
        return None
    return (client_factory or _default_client)(public_key=public_key, secret_key=secret_key)


def _default_client(**kwargs: Any) -> Any:  # pragma: no cover - real SDK, live use only
    from langfuse import Langfuse

    return Langfuse(**kwargs)


def _guard(action: Callable[[], Any]) -> Any | None:
    try:
        return action()
    except Exception as exc:
        logger.warning("Langfuse call failed, benchmark continues: %s", exc)
        return None


def ensure_dataset(client: Any, name: str, *, description: str | None = None) -> Any | None:
    """OBS-16: the dataset, created if it does not already exist."""
    existing = _guard(lambda: client.get_dataset(name))
    if existing is not None:
        return existing
    return _guard(lambda: client.create_dataset(name=name, description=description))


def add_dataset_item(
    client: Any,
    dataset_name: str,
    *,
    input: Any,
    expected_output: Any | None = None,
    metadata: Any | None = None,
) -> Any | None:
    """OBS-16: add one item to `dataset_name`, fed from `benchmarks/summaries/cases/`."""
    return _guard(
        lambda: client.create_dataset_item(
            dataset_name=dataset_name,
            input=input,
            expected_output=expected_output,
            metadata=metadata,
        )
    )


def record_judge_scores(
    client: Any,
    *,
    name: str,
    source_text: str,
    summary: str,
    fidelity: float,
    coverage: float,
    rationale: str,
) -> None:
    """OBS-15: an explicit generation representing this one evaluation, scored with
    `fidelity` and `coverage` — see the module docstring for why this generation,
    created here, is "the generation concerned" rather than a historical one."""
    generation = _guard(
        lambda: client.start_generation(
            name="eval_summary_judge",
            input={"source_text": source_text, "summary": summary},
            output={"rationale": rationale},
        )
    )
    if generation is None:
        return
    _guard(generation.end)
    _guard(
        lambda: client.create_score(
            trace_id=generation.trace_id,
            observation_id=generation.id,
            name=f"{name}_fidelity",
            value=fidelity,
            data_type="NUMERIC",
        )
    )
    _guard(
        lambda: client.create_score(
            trace_id=generation.trace_id,
            observation_id=generation.id,
            name=f"{name}_coverage",
            value=coverage,
            data_type="NUMERIC",
            comment=rationale,
        )
    )


def project_monthly_units(units_per_document: int, documents_per_month: int) -> int:
    """OBS-18: a rough monthly projection — each judged case ingests one generation
    plus two scores, treated here as `units_per_document` observations."""
    return units_per_document * documents_per_month


def exceeds_quota(projected_units: int, quota: int = LANGFUSE_FREE_QUOTA_UNITS_PER_MONTH) -> bool:
    """OBS-18: whether the projection exceeds the free-tier quota — if so, `sample_rate`
    should be lowered for P11 and P5's vision fallback first."""
    return projected_units > quota
