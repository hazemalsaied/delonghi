"""`delonghi export DOC [--format FMT...]`: relaunch P13 (§11), optionally limited to
the given formats for this one call only."""

from __future__ import annotations

from typing import Annotated, Any

import typer

from delonghi.cli.pipeline import pipeline_context
from delonghi.cli.resolve import latest_job, resolve_document
from delonghi.cli.runtime import (
    DEFAULT_RUNS_DIR,
    EXIT_ERROR,
    ConfigOption,
    JsonOption,
    RunsDirOption,
    cli_errors,
    echo_json,
)
from delonghi.core.errors import ValidationRequiredError
from delonghi.core.models import DocumentState, StepStatus
from delonghi.core.orchestrator import Orchestrator

_VALIDATED_STATES = {
    DocumentState.GENERATION_SCHEDULED,
    DocumentState.GENERATION_RUNNING,
    DocumentState.COMPLETED,
}


def register(app: typer.Typer) -> None:
    @app.command()
    @cli_errors
    def export(
        doc: Annotated[str, typer.Argument(help="PDF path or slug.")],
        formats: Annotated[
            list[str] | None,
            typer.Option("--format", help="Limit this run to these formats (repeatable)."),
        ] = None,
        config: ConfigOption = None,
        runs_dir: RunsDirOption = DEFAULT_RUNS_DIR,
        as_json: JsonOption = False,
    ) -> None:
        """Relaunch the export step (P13), optionally limited to `--format`."""
        with pipeline_context(runs_dir, config) as pc:
            book = resolve_document(doc, pc.ports.state_store)
            if book.state not in _VALIDATED_STATES:
                raise ValidationRequiredError(f"export: validate {book.slug} before exporting")
            job = latest_job(pc.ports.state_store, book.slug)
            if job is None:
                raise typer.BadParameter(f"no job for {book.slug}", param_hint="DOC")

            run_config = pc.local.config
            if formats:
                run_config = run_config.model_copy(
                    update={
                        "steps": run_config.steps.model_copy(
                            update={
                                "export": run_config.steps.export.model_copy(
                                    update={"formats": formats}
                                )
                            }
                        )
                    }
                )
            orchestrator = Orchestrator(
                ports=pc.ports, config=run_config, steps=pc.orchestrator.steps.values()
            )
            outcome = orchestrator.run_step(job.id, "P13")

        data: dict[str, Any] = outcome.model_dump(mode="json")
        if as_json:
            echo_json(data)
        else:
            error = f"  [{outcome.error.code}]" if outcome.error else ""
            typer.echo(f"{outcome.step}  {outcome.status.value}{error}")
        if outcome.status is StepStatus.FAILED:
            raise typer.Exit(EXIT_ERROR)
