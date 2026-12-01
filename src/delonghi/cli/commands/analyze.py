"""`delonghi analyze PDF`: ingest a PDF and run sequence A (SEQ-01, SEQ-02)."""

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
from delonghi.core.models import DocumentState, JobMode
from delonghi.core.steps.p0_ingest import ingest_pdf

_PENDING_STATES = {DocumentState.AWAITING_VALIDATION, DocumentState.GENERATION_SCHEDULED}


def register(app: typer.Typer) -> None:
    @app.command()
    @cli_errors
    def analyze(
        pdf: Annotated[Path, typer.Argument(help="PDF file to ingest and analyze.", exists=True)],
        owner: Annotated[str, typer.Option("--owner", help="Owner of the new document.")] = "local",
        config: ConfigOption = None,
        runs_dir: RunsDirOption = DEFAULT_RUNS_DIR,
        as_json: JsonOption = False,
    ) -> None:
        """Ingest a PDF and run sequence A (P0 to P8) up to its review (SEQ-01, SEQ-02)."""
        with pipeline_context(runs_dir, config) as pc:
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
                mode=JobMode.ONESHOT,
            )
            pc.ports.state_store.save_job(job)
            report = pc.runner.run_analysis(job.id)

        data: dict[str, Any] = {
            "slug": outcome.book.slug,
            "state": report.state.value,
            "alerts": [a.model_dump(mode="json") for a in report.alerts],
        }
        if as_json:
            echo_json(data)
        else:
            typer.echo(f"{outcome.book.slug}  {report.state.value}")
            for alert in report.alerts:
                typer.echo(f"  [{alert.code}] {alert.message}")
        if report.state is DocumentState.FAILED:
            raise typer.Exit(EXIT_ERROR)
        if report.state in _PENDING_STATES:
            raise typer.Exit(EXIT_PENDING)
