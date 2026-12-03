"""`delonghi batch DIR [--llm-schedule now|off-peak] [--wait]`: run sequence A for
every PDF in a directory (SEQ-10, SCH-07, SCH-09).

`--llm-schedule`/`--wait` only affect sequence A indirectly, through the
review-gate auto-path's own call into sequence B (`_start_generation`, SCH-03):
sequence A's own steps (P1, P3, P4) are not deferred by this ticket (documented
limitation, confirmed with the user) — `--wait` here does not sleep for them.
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, Any

import typer

from delonghi.cli.pipeline import new_job, pipeline_context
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
from delonghi.core.errors import DelonghiError
from delonghi.core.models import DocumentState, JobMode, LlmSchedule
from delonghi.core.steps.p0_ingest import ingest_pdf

_LLM_SCHEDULE_CHOICES = {"now": LlmSchedule.NOW, "off-peak": LlmSchedule.OFF_PEAK}


def register(app: typer.Typer) -> None:
    @app.command()
    @cli_errors
    def batch(
        directory: Annotated[Path, typer.Argument(help="Directory of PDF files.", exists=True)],
        owner: Annotated[
            str, typer.Option("--owner", help="Owner of the new documents.")
        ] = "local",
        llm_schedule: Annotated[
            str | None,
            typer.Option("--llm-schedule", help="Override the planning mode: now or off-peak."),
        ] = None,
        wait: Annotated[
            bool,
            typer.Option(
                "--wait", help="Accepted for CLI-syntax compliance; no effect in this ticket."
            ),
        ] = False,
        config: ConfigOption = None,
        runs_dir: RunsDirOption = DEFAULT_RUNS_DIR,
        as_json: JsonOption = False,
    ) -> None:
        """Run sequence A for every PDF in `directory`; one failure does not stop the rest (SEQ-10)."""
        if llm_schedule is not None and llm_schedule not in _LLM_SCHEDULE_CHOICES:
            raise typer.BadParameter(
                f"must be one of {sorted(_LLM_SCHEDULE_CHOICES)}", param_hint="--llm-schedule"
            )
        schedule_override = _LLM_SCHEDULE_CHOICES.get(llm_schedule) if llm_schedule else None
        del wait  # accepted, no effect yet (see module docstring)
        pdfs = sorted(directory.glob("*.pdf"))
        results: list[dict[str, Any]] = []
        any_pending = False
        any_failed = False
        with pipeline_context(runs_dir, config) as pc:
            for pdf in pdfs:
                try:
                    outcome = ingest_pdf(
                        pdf.read_bytes(),
                        filename=pdf.name,
                        owner_id=owner,
                        ports=pc.ports,
                        config=pc.local.config,
                    )
                    job = new_job(
                        pc.ports.clock,
                        pc.local.config,
                        slug=outcome.book.slug,
                        version=1,
                        user_id=owner,
                        mode=JobMode.BATCH,
                        batch_id=directory.name,
                        llm_schedule=schedule_override,
                    )
                    pc.ports.state_store.save_job(job)
                    report = pc.runner.run_analysis(job.id)
                    if report.state in (
                        DocumentState.AWAITING_VALIDATION,
                        DocumentState.GENERATION_SCHEDULED,
                    ):
                        any_pending = True
                    elif report.state is DocumentState.FAILED:
                        any_failed = True
                    results.append(
                        {"pdf": pdf.name, "slug": outcome.book.slug, "state": report.state.value}
                    )
                except (DelonghiError, OSError) as exc:
                    any_failed = True
                    results.append({"pdf": pdf.name, "slug": None, "error": str(exc)})

        if as_json:
            echo_json({"results": results})
        else:
            for entry in results:
                status = entry.get("state") or f"error: {entry.get('error')}"
                typer.echo(f"{entry['pdf']}  {status}")
        if any_failed:
            raise typer.Exit(EXIT_ERROR)
        if any_pending:
            raise typer.Exit(EXIT_PENDING)
