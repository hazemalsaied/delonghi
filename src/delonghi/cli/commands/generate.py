"""`delonghi generate DOC [--llm-schedule now|off-peak] [--wait]`: run sequence B
(P9 to P13) for a validated document (SCH-07 to SCH-09, §11).

A document reaches `generation_scheduled` through `validate` (or the review-gate
auto-path) when `_start_generation` finds it is currently DeepSeek peak time for an
`off_peak` job (SCH-03). `generate` is how that deferred run is later launched:
`--llm-schedule now` forces it immediately regardless of the time (SCH-08); the
default (or `--llm-schedule off-peak`) respects the plan, printing the resume time
and, with `--wait`, sleeping the clock until then before running (SCH-09).
"""

from __future__ import annotations

from typing import Annotated, Any

import typer

from delonghi.cli.pipeline import pipeline_context
from delonghi.cli.resolve import latest_job, resolve_document
from delonghi.cli.runtime import (
    DEFAULT_RUNS_DIR,
    EXIT_ERROR,
    EXIT_PENDING,
    ConfigOption,
    JsonOption,
    RunsDirOption,
    cli_errors,
    echo_json,
)
from delonghi.core.models import DocumentState, LlmSchedule

_LLM_SCHEDULE_CHOICES = {"now": LlmSchedule.NOW, "off-peak": LlmSchedule.OFF_PEAK}


def register(app: typer.Typer) -> None:
    @app.command()
    @cli_errors
    def generate(
        doc: Annotated[str, typer.Argument(help="PDF path or slug.")],
        llm_schedule: Annotated[
            str | None,
            typer.Option(
                "--llm-schedule",
                help="now forces immediate execution (SCH-08); off-peak (default) respects planning.",
            ),
        ] = None,
        wait: Annotated[
            bool,
            typer.Option("--wait", help="Sleep until the off-peak window, then run (SCH-09)."),
        ] = False,
        config: ConfigOption = None,
        runs_dir: RunsDirOption = DEFAULT_RUNS_DIR,
        as_json: JsonOption = False,
    ) -> None:
        """Run sequence B (P9 to P13) for a document already validated."""
        if llm_schedule is not None and llm_schedule not in _LLM_SCHEDULE_CHOICES:
            raise typer.BadParameter(
                f"must be one of {sorted(_LLM_SCHEDULE_CHOICES)}", param_hint="--llm-schedule"
            )
        force_now = llm_schedule == "now"

        with pipeline_context(runs_dir, config) as pc:
            store = pc.ports.state_store
            book = resolve_document(doc, store)
            job = latest_job(store, book.slug)
            if job is None:
                raise typer.BadParameter(f"no job for {book.slug}", param_hint="DOC")

            resume_at = None
            if not force_now and book.state is DocumentState.GENERATION_SCHEDULED:
                due_dates = [s.scheduled_for for s in job.steps if s.scheduled_for is not None]
                resume_at = min(due_dates) if due_dates else None

            now = pc.ports.clock.now()
            if resume_at is not None and resume_at > now:
                if wait:
                    pc.ports.clock.sleep((resume_at - now).total_seconds())
                else:
                    data: dict[str, Any] = {
                        "slug": book.slug,
                        "state": book.state.value,
                        "resume_at": resume_at.isoformat(),
                    }
                    if as_json:
                        echo_json(data)
                    else:
                        typer.echo(f"{book.slug}  {book.state.value}  resume at {resume_at}")
                    raise typer.Exit(EXIT_PENDING)

            report = pc.runner.run_generation(job.id)
            book = store.get_book(book.slug)  # type: ignore[assignment]

        data = {"slug": book.slug, "state": report.state.value}
        if as_json:
            echo_json(data)
        else:
            typer.echo(f"{book.slug}  {report.state.value}")
        if report.state is DocumentState.FAILED:
            raise typer.Exit(EXIT_ERROR)
