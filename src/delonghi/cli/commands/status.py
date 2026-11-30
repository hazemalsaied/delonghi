"""`delonghi status DOC`: status of each step (CLI-05)."""

from __future__ import annotations

from typing import Annotated, Any

import typer

from delonghi.cli.resolve import latest_job, resolve_document
from delonghi.cli.runtime import (
    DEFAULT_RUNS_DIR,
    EXIT_PENDING,
    ConfigOption,
    JsonOption,
    RunsDirOption,
    cli_errors,
    echo_json,
    local_context,
)
from delonghi.core.models import StepStatus

PENDING = {StepStatus.REVIEW, StepStatus.SCHEDULED}


def register(app: typer.Typer) -> None:
    @app.command()
    @cli_errors
    def status(
        doc: Annotated[str, typer.Argument(help="PDF path or slug.")],
        config: ConfigOption = None,
        runs_dir: RunsDirOption = DEFAULT_RUNS_DIR,
        as_json: JsonOption = False,
    ) -> None:
        """Show the status of each step of a document."""
        with local_context(runs_dir, config) as ctx:
            book = resolve_document(doc, ctx.store)
            job = latest_job(ctx.store, book.slug)
        data: dict[str, Any] = {
            "slug": book.slug,
            "state": book.state.value,
            "version": job.version if job else book.current_version,
            "job_id": job.id if job else None,
            "steps": [step.model_dump(mode="json") for step in (job.steps if job else [])],
        }
        if as_json:
            echo_json(data)
        else:
            typer.echo(f"{book.slug}  v{data['version']}  {book.state.value}")
            for step in data["steps"]:
                error = f"  [{step['error']['code']}]" if step["error"] else ""
                typer.echo(f"  {step['step']:<4} {step['status']}{error}")
        if job and any(step.status in PENDING for step in job.steps):
            raise typer.Exit(EXIT_PENDING)
